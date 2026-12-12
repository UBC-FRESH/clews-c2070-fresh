#!/usr/bin/env python3
"""Build the per-block national land base on the 990 m block frame.

Three labelled cases are emitted on the same grid, joined to
``national_block_frame_v1`` on ``(cell_row, cell_col)``:

* ``permanent_exclusions`` — the land base of record (maintainer decision of
  2026-12-12): forested (SCANFI treed, land-cover classes 5/6/7) minus
  protected areas (CPCAD) minus private and non-tenured land.  **No**
  current-condition and **no** economic attribute is applied: age, height,
  biomass, crown closure, 2020 burn status, road distance and slope are all
  excluded from the land base, and access is left unpriced.
* ``v3_core30`` — the current-condition screen, kept as a labelled alternative.
* ``v2_core30`` — the same screen without the slope overlay, kept as a labelled
  alternative.

Nothing here is a legal timber harvesting landbase (THLB), an AAC landbase, or
an operability model.  ``legal_thlb`` is emitted as ``False`` on every row and
is never derived from any input.

Method
------
1. Reuse ``build_operable_proxy`` / ``build_operable_proxy_v2`` unchanged for
   the grid, the province/ecodistrict attribution, the NBAC 2020 burn mask, the
   NRN road-distance transform, and the per-strip block counts.  The raster work
   is not reimplemented: the v2 strip worker is called directly.
2. Reproduce the published v2 province/ecoprovince tables from the same block
   counts and fail loudly when the reproduction does not match, so the block
   decomposition is provably the published screen.
3. Reduce the same counts to the ``screen_core30`` block area (SCANFI median age
   >= 30 years, NBAC 2020 burned pixels excluded, block centre within 10 km of a
   public NRN road) and to the plain treed block area (land-cover classes
   5/6/7, no screen at all).
4. Join those block areas to ``national_block_frame_v1`` cells on
   ``(cell_row, cell_col)``, and resolve the managed share and the >30 % slope
   share on the *frame's own* province/ecoprovince attribution.
5. Emit the three labelled cases.  The ``permanent_exclusions`` case applies the
   managed share — the existing ``build_managed_landbase`` construction, tenure
   union minus CPCAD — to the block frame's own SCANFI treed area.

Coverage policy
---------------
* A jurisdiction with no accepted 2016 tenure source (NU, PE) carries
  ``coverage_status = no_tenure_coverage`` and a blank eligible area, never zero.
* A cell whose frame ecoprovince is ``UNASSIGNED`` carries
  ``coverage_status = outside_ecoprovince`` and a blank eligible area.  It is
  never nearest-filled into an ecoprovince.
* A covered jurisdiction/ecoprovince pair with no tenure footprint carries
  ``coverage_status = tenure_zero_share`` and an explicit zero, which is the
  published v2 rule and is labelled so it is never silent.

Run:
    .venv/bin/python scripts/national/build_block_landbase_filter.py \
        --data-root data --workers 24
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import subprocess
import sys
import tempfile
import time
from datetime import UTC, datetime
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy.ndimage import distance_transform_edt

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_operable_proxy as v1
import build_operable_proxy_v2 as v2
import build_operable_proxy_v3 as v3

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from workflows.national.rsyc_block_estate.artifacts import quarantine_output_dir

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATA_ROOT = REPO_ROOT / "data"
DEFAULT_OUT_RELATIVE = "derived/national/assortments/national_block_landbase_v1"
DEFAULT_FRAME_RELATIVE = "derived/national/assortments/national_block_frame_v1"
DEFAULT_MANAGED_RELATIVE = "derived/national/managed_landbase"

ARTIFACT = "national_block_landbase_v1"
SCHEMA_VERSION = "national_block_landbase_manifest_v1"
EVIDENCE_LABEL = "model_estimate"
REPRODUCED_V2_NAME = "reproduced_v2_by_ecoprovince.csv"

DEFAULT_CASE = "v3_core30"
ALTERNATIVE_CASE = "v2_core30"
PERMANENT_EXCLUSION_CASE = "permanent_exclusions"
ROAD_MAX_M = 10_000.0
SLOPE_THRESHOLD_PCT = 30.0

SCREENED_BASE_COLUMN = "screened_merchantable_ha"
FRAME_TREED_BASE_COLUMN = "area_ha"

# ``screen_case`` is the artifact's case key and is kept for the annualization
# contract; ``permanent_exclusions`` is not a screen and applies no screen.
LAND_BASE_CASES: tuple[dict[str, Any], ...] = (
    {
        "screen_case": ALTERNATIVE_CASE,
        "label": (
            "v2 screen_core30: SCANFI median age >= 30 years, NBAC 2020 burned "
            "pixels excluded, block centre within 10 km of a public NRN road; "
            "tenure managed share applied"
        ),
        "v2_screen_case": "screen_core30",
        "cells_base_column": SCREENED_BASE_COLUMN,
        "base_area_basis": "v2_screen_core30_scanfi_block_area",
        "slope_threshold_pct": None,
        "weight_source": "tenure_2016_ecoprovince_managed_share",
    },
    {
        "screen_case": DEFAULT_CASE,
        "label": (
            "v3 core30: v2 screen_core30 with the >30 % slope share removed on "
            "the published 960 m forest-weighted ecoprovince overlay"
        ),
        "v2_screen_case": "screen_core30",
        "cells_base_column": SCREENED_BASE_COLUMN,
        "base_area_basis": "v2_screen_core30_scanfi_block_area",
        "slope_threshold_pct": SLOPE_THRESHOLD_PCT,
        "weight_source": (
            "tenure_2016_ecoprovince_managed_share+slope_gt30_ecoprovince_overlay"
        ),
    },
    {
        "screen_case": PERMANENT_EXCLUSION_CASE,
        "label": (
            "permanent exclusions only: the block frame's own SCANFI treed area "
            "(land-cover classes 5/6/7) times the managed share (2016 tenure "
            "union minus CPCAD); no age, height, biomass, closure, burn, road "
            "distance or slope screen, and no netdown of any kind"
        ),
        "v2_screen_case": None,
        "cells_base_column": FRAME_TREED_BASE_COLUMN,
        "base_area_basis": "block_frame_scanfi_treed_area",
        "slope_threshold_pct": None,
        "weight_source": "tenure_2016_ecoprovince_managed_share",
    },
)
CASE_ORDER = {
    definition["screen_case"]: index for index, definition in enumerate(LAND_BASE_CASES)
}

STATUS_TENURE_COVERED = "tenure_covered"
STATUS_TENURE_ZERO_SHARE = "tenure_zero_share"
STATUS_NO_TENURE_COVERAGE = "no_tenure_coverage"
STATUS_OUTSIDE_ECOPROVINCE = "outside_ecoprovince"

WEIGHT_SOURCE_NOT_APPLIED_TENURE = "not_applied_no_tenure_coverage"
WEIGHT_SOURCE_NOT_APPLIED_ECOPROVINCE = "not_applied_outside_ecoprovince"

UNASSIGNED_ECOPROVINCE = "UNASSIGNED"

FRAME_CELL_COLUMNS: tuple[str, ...] = (
    "block_id",
    "cell_row",
    "cell_col",
    "province",
    "ecoprovince",
    "ecoprovince_id",
    "area_ha",
    "forest_pixels",
    "weight_source",
    "weight_fallback",
    "ecodistrict_status",
    "tile_id",
)

CELL_ARTIFACT_COLUMNS: tuple[str, ...] = (
    "block_id",
    "cell_row",
    "cell_col",
    "province",
    "ecoprovince",
    "screen_case",
    "base_area_basis",
    "frame_area_ha",
    "screened_merchantable_ha",
    "managed_share",
    "slope_share_gt30",
    "eligible_area_ha",
    "coverage_status",
    "weight_source",
    "species_weight_source",
    "frame_weight_fallback",
    "slope_stats_available",
    "no_tenure_coverage",
    "outside_ecoprovince",
    "legal_thlb",
    "model_estimate",
    "sensitivity_only",
    "national_claim",
    "policy_grade",
    "supply_total_published",
)

GAPS: tuple[dict[str, str], ...] = (
    {
        "gap_id": "legal_thlb_missing",
        "scope": "all",
        "status": "open",
        "detail": (
            "No legal timber harvesting landbase boundary is used. Tenure is a "
            "rights footprint, not a harvest-landbase determination, and the only "
            "THLB raster in the workspace is a BC-only layer whose provenance, "
            "licence, vintage, and access path are not recorded."
        ),
        "effect": "Every row carries legal_thlb = false and is a screening proxy.",
    },
    {
        "gap_id": "no_tenure_coverage_nu_pe",
        "scope": "NU, PE",
        "status": "open",
        "detail": "No accepted 2016 tenure source exists for Nunavut or PEI.",
        "effect": "Eligible area is blank, never zero.",
    },
    {
        "gap_id": "treed_outside_rsyc_ecoprovince",
        "scope": "all",
        "status": "open",
        "detail": (
            "Cells whose frame ecoprovince is UNASSIGNED have no RSYC ecoprovince "
            "and therefore no managed share and no slope share."
        ),
        "effect": (
            "Eligible area is blank and the cell is flagged; it is never "
            "nearest-filled into an ecoprovince."
        ),
    },
    {
        "gap_id": "blocks_outside_block_frame",
        "scope": "all",
        "status": "open",
        "detail": (
            "The WS4 node grid does not cover every 990 m block that carries "
            "screened area, so the block frame is a strict subset of the screen "
            "grid."
        ),
        "effect": (
            "The screened area outside the frame is reported per province and is "
            "never silently dropped from the published comparison."
        ),
    },
    {
        "gap_id": "slope_overlay_assumption",
        "scope": "all",
        "status": "documented",
        "detail": (
            "The >30 % slope share is the published 960 m forest-weighted "
            "ecoprovince overlay from the national slope screen. It assumes the "
            "v2 screens are independent of slope inside a province/ecoprovince."
        ),
        "effect": (
            "The slope adjustment is an ecoprovince overlay, not a per-block "
            "slope classification; the per-block slope share is reported so the "
            "applied weight is auditable."
        ),
    },
    {
        "gap_id": "nbac_2020_annual_only",
        "scope": "all",
        "status": "documented",
        "detail": "The NBAC bundle is the 2020 annual vintage only.",
        "effect": "The disturbance screen is an annual 2020 burned/not-burned mask.",
    },
    {
        "gap_id": "nrn_public_roads_only",
        "scope": "all",
        "status": "documented",
        "detail": (
            "NRN is the public road network; resource, industrial, winter, and "
            "decommissioned roads are not represented."
        ),
        "effect": "Road distance is an optimistic public-road access proxy.",
    },
    {
        "gap_id": "managed_share_uniform_in_ecoprovince",
        "scope": "all",
        "status": "documented",
        "detail": (
            "The managed share is uniform inside each province/ecoprovince; tenure "
            "is not re-intersected with the age, burn, road, or slope rasters."
        ),
        "effect": "Spatial tenure pattern inside an ecoprovince is not represented.",
    },
    {
        "gap_id": "no_ownership_layer_private_land_is_tenure_derived",
        "scope": "all",
        "status": "open",
        "detail": (
            "There is no ownership or private-land layer anywhere in the "
            "repository. Private land falls out of the land base only as a side "
            "effect of the 2016 tenure union, so the private-land exclusion is "
            "tenure-derived and not ownership-derived. ca_t12_forown_area_en.csv "
            "(forest area by ownership, the only NFI route to an ownership "
            "screen) is not downloaded."
        ),
        "effect": (
            "The permanent-exclusion land base cannot state how much private "
            "forest it removes; it states only that non-tenured land is removed."
        ),
    },
    {
        "gap_id": "tenure_2016_vintage_and_fragmentary_coverage",
        "scope": "all",
        "status": "open",
        "detail": (
            "The tenure compilation is GFW Canada Forest Tenures 2016 with "
            "licence recorded as unknown_public. NL (4.7 % of SCANFI forest) and "
            "NT (1.9 %) coverage is fragmentary, so their proxies are lower "
            "bounds; BC volume-based tenures cover almost the whole province, so "
            "the BC proxy is an upper bound."
        ),
        "effect": (
            "The permanent-exclusion land base inherits the 2016 vintage and the "
            "per-jurisdiction direction of the tenure compilation."
        ),
    },
    {
        "gap_id": "cpcad_exclusion_is_conservative",
        "scope": "all",
        "status": "documented",
        "detail": (
            "Every CPCAD polygon is excluded, including IUCN category VI areas "
            "that may permit forestry."
        ),
        "effect": "The protected-area exclusion is conservative by construction.",
    },
    {
        "gap_id": "access_is_unpriced",
        "scope": "all",
        "status": "open",
        "detail": (
            "No road construction, road maintenance or haul economics exist "
            "anywhere in the WS4 scheduler, and none is built here."
        ),
        "effect": (
            "Every supply figure computed on this land base is an upper bound "
            "until road economics are wired into the scheduler."
        ),
    },
    {
        "gap_id": "frame_treed_area_excludes_age_nodata_pixels",
        "scope": "all",
        "status": "documented",
        "detail": (
            "The permanent-exclusion case applies the managed share to the block "
            "frame's own SCANFI treed area, which is the WS4 estate cell area and "
            "therefore excludes treed pixels whose SCANFI median age is "
            "non-positive and blocks outside the WS4 node grid."
        ),
        "effect": (
            "The per-block permanent-exclusion total is below the published "
            "managed-landbase proxy; the difference is decomposed exactly and "
            "never netted down further."
        ),
    },
)


class LandbaseError(ValueError):
    """Raised when the per-block land-base filter cannot be built as specified."""


def utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(8 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def git_commit() -> str | None:
    try:
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return None
    return result.stdout.strip() or None


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", type=Path, default=DEFAULT_DATA_ROOT)
    parser.add_argument("--out-dir", type=Path, default=None)
    parser.add_argument("--frame-dir", type=Path, default=None)
    parser.add_argument("--managed-dir", type=Path, default=None)
    parser.add_argument("--slope-dir", type=Path, default=None)
    parser.add_argument("--workers", type=int, default=24)
    args = parser.parse_args()

    data_root = args.data_root
    args.out_dir = args.out_dir or data_root / DEFAULT_OUT_RELATIVE
    args.frame_dir = args.frame_dir or data_root / DEFAULT_FRAME_RELATIVE
    args.managed_dir = args.managed_dir or data_root / DEFAULT_MANAGED_RELATIVE
    args.slope_dir = args.slope_dir or (
        data_root / DEFAULT_MANAGED_RELATIVE / "slope_screen"
    )
    args.published_v2_dir = args.managed_dir / "operable_proxy_v2"
    args.published_v3_dir = args.managed_dir / "operable_proxy_v3"
    return args


def repo_view(data_root: Path, relative: str) -> Path:
    """Return a REPO_ROOT-visible path for an input the v1/v2 helpers record.

    ``build_operable_proxy`` and ``build_operable_proxy_v2`` record input paths
    with ``Path.relative_to(REPO_ROOT)``, so every path handed to them must live
    under the repository root.  A data root outside the checkout is exposed
    through an ignored ``tmp/`` symlink instead of being copied.
    """
    path = data_root / relative
    if path.is_relative_to(REPO_ROOT):
        return path
    link = REPO_ROOT / "tmp" / "data-root"
    if link.is_symlink() and link.resolve() != data_root.resolve():
        raise LandbaseError(
            f"{link} already points at {link.resolve()}, not {data_root.resolve()}"
        )
    if not link.exists():
        link.parent.mkdir(parents=True, exist_ok=True)
        link.symlink_to(data_root, target_is_directory=True)
    return link / relative


def build_helper_args(args: argparse.Namespace) -> argparse.Namespace:
    """Return the argument namespace the v1/v2 helper functions expect."""
    data_root = args.data_root
    return argparse.Namespace(
        scanfi_dir=repo_view(data_root, "raw/scanfi/v2"),
        rsyc=repo_view(data_root, "raw/national/rsyc/RSYC_ecostrat.gpkg"),
        provinces=repo_view(
            data_root, "raw/boundaries/canada_adm1_geoboundaries_simplified.geojson"
        ),
        managed_dir=repo_view(data_root, DEFAULT_MANAGED_RELATIVE),
        nbac=repo_view(data_root, "raw/nrcan/nbac/NBAC_2020_20260513.zip"),
        nrn_dir=repo_view(data_root, "raw/nrn"),
        out_dir=args.out_dir,
        workers=args.workers,
    )


def build_attribution(
    helper_args: argparse.Namespace, grid: dict[str, Any]
) -> dict[str, Any]:
    """Reproduce the v2 block attribution exactly, nearest-unit fill included."""
    (
        provinces,
        province_names,
        districts,
        ecoprovinces,
        _lookup,
        district_to_ecoprovince,
    ) = v1.load_attribution(helper_args, grid)

    province_ids, province_fill = v1.fill_missing_ids(
        v1.rasterize_units(
            provinces, "province_id", grid["block_transform"], grid["shape"], grid["crs"]
        )
    )
    district_ids, district_fill = v1.fill_missing_ids(
        v1.rasterize_units(
            districts,
            "ecodistrict_id",
            grid["block_transform"],
            grid["shape"],
            grid["crs"],
        )
    )

    max_district = int(district_ids.max())
    district_lookup = np.zeros(max_district + 1, dtype=np.int16)
    for district_id, eco_index in district_to_ecoprovince.items():
        if district_id <= max_district:
            district_lookup[int(district_id)] = int(eco_index)
    ecoprovince_ids = district_lookup[district_ids]
    del district_ids
    if (ecoprovince_ids == 0).any():
        raise LandbaseError("some blocks have no ecoprovince after the nearest-unit fill")

    return {
        "province_ids": province_ids,
        "ecoprovince_ids": ecoprovince_ids,
        "ecoprovinces": ecoprovinces,
        "province_names": province_names,
        "province_fill": province_fill,
        "district_fill": district_fill,
    }


def scan_blocks(
    helper_args: argparse.Namespace,
    grid: dict[str, Any],
    burn_geometries: list[Any],
    workers: int,
) -> tuple[np.ndarray, np.ndarray]:
    """Run the v2 strip worker over the whole grid and keep the block counts."""
    strip_count = math.ceil(grid["block_rows"] / v2.STRIP_BLOCKS)
    counts = np.zeros(
        (len(v2.V2_CASES), grid["block_rows"], grid["block_cols"]), dtype=np.int32
    )
    pixel_totals = np.zeros(len(v2.V2_CASES), dtype=np.int64)

    with Pool(
        processes=workers,
        initializer=v2._init_worker,
        initargs=(str(helper_args.scanfi_dir), grid, burn_geometries),
    ) as pool:
        for completed, result in enumerate(
            pool.imap_unordered(v2.summarise_strip, range(strip_count), chunksize=1),
            start=1,
        ):
            start_row = result["block_row_start"]
            end_row = start_row + result["block_rows"]
            counts[:, start_row:end_row, :] = result["counts"]
            pixel_totals += result["pixel_totals"]
            if completed % 10 == 0 or completed == strip_count:
                print(f"  {completed}/{strip_count} strips", flush=True)
    return counts, pixel_totals


def screened_core30_block_ha(
    counts: np.ndarray, road_distance_m: np.ndarray
) -> np.ndarray:
    """Return the v2 ``screen_core30`` area of every 990 m block in hectares.

    The arithmetic is the v2 block arithmetic in the same order, so a province
    sum of this array reproduces the published v2 ``screen_core30`` screened
    merchantable area.
    """
    age30 = counts[v2.V2_CASE_INDEX["age_ge_30"]].astype(np.float64) * v1.PIXEL_HA
    burn30 = counts[v2.V2_CASE_INDEX["burn_age30"]].astype(np.float64) * v1.PIXEL_HA
    return (age30 - burn30) * (road_distance_m <= ROAD_MAX_M)


def treed_block_ha(counts: np.ndarray) -> np.ndarray:
    """Return the SCANFI treed area of every 990 m block in hectares.

    This is the ``treed`` case of the v2 strip worker — land-cover classes 5/6/7
    with no screen of any kind — so a province sum reproduces the published v2
    national treed area.
    """
    return counts[v2.V2_CASE_INDEX["treed"]].astype(np.float64) * v1.PIXEL_HA


def build_key_tables(
    unit_frame: pd.DataFrame,
    slope_shares: pd.DataFrame,
    province_index: dict[str, int],
    ecoprovince_index: dict[str, int],
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return flat ``province_id * 1000 + ecoprovince_index`` weight tables."""
    province_id = unit_frame["province"].map(province_index)
    eco_index = unit_frame["ecoprovince"].map(ecoprovince_index)
    if province_id.isna().any() or eco_index.isna().any():
        raise LandbaseError("the reproduced v2 unit frame is not on the v2 attribution")

    size = (max(province_index.values()) + 1) * 1000
    share_flat = np.full(size, np.nan, dtype=np.float64)
    slope_flat = np.full(size, np.nan, dtype=np.float64)
    slope_available_flat = np.zeros(size, dtype=bool)

    key = (
        province_id.to_numpy(dtype=np.int64) * 1000
        + eco_index.to_numpy(dtype=np.int64)
    )
    share_flat[key] = unit_frame["managed_share"].to_numpy(dtype=np.float64)

    merged = unit_frame[["province", "ecoprovince"]].merge(
        slope_shares, on=["province", "ecoprovince"], how="left", validate="one_to_one"
    )
    if merged["share_gt30"].isna().any():
        missing = merged.loc[merged["share_gt30"].isna(), ["province", "ecoprovince"]]
        raise LandbaseError(
            "the slope overlay has no row for reproduced v2 pairs: "
            f"{missing.to_dict('records')}"
        )
    slope_flat[key] = merged["share_gt30"].to_numpy(dtype=np.float64)
    slope_available_flat[key] = merged["slope_stats_available"].to_numpy(dtype=bool)
    return share_flat, slope_flat, slope_available_flat


def province_totals(
    province_ids: np.ndarray, weights: np.ndarray, province_names: dict[int, str]
) -> dict[str, float]:
    """Sum a block weight array by the v2 province attribution."""
    totals = np.bincount(
        province_ids.ravel(),
        weights=weights.ravel(),
        minlength=max(province_names) + 1,
    )
    return {name: float(totals[index]) for index, name in province_names.items()}


def load_frame_cells(path: Path) -> pd.DataFrame:
    if not path.exists():
        raise FileNotFoundError(f"required block-frame cell table missing: {path}")
    cells = pd.read_parquet(path, columns=list(FRAME_CELL_COLUMNS))
    if cells.empty:
        raise LandbaseError(f"block-frame cell table is empty: {path}")
    if cells.duplicated(["cell_row", "cell_col"]).any():
        raise LandbaseError("block-frame cells are not unique on (cell_row, cell_col)")
    for column in ("province", "ecoprovince", "weight_source"):
        cells[column] = cells[column].astype(str)
    return cells


def attach_block_screen(
    cells: pd.DataFrame, screened_ha: np.ndarray, grid: dict[str, Any]
) -> pd.DataFrame:
    """Join the per-block screen area onto the frame cells by grid position."""
    rows = cells["cell_row"].to_numpy(dtype=np.int64)
    cols = cells["cell_col"].to_numpy(dtype=np.int64)
    if rows.min() < 0 or cols.min() < 0:
        raise LandbaseError("block-frame cells carry a negative grid index")
    if rows.max() >= grid["block_rows"] or cols.max() >= grid["block_cols"]:
        raise LandbaseError(
            "block-frame cells fall outside the screen grid; the two grids are "
            "not the same 990 m block grid"
        )
    out = cells.copy()
    out["screened_merchantable_ha"] = screened_ha[rows, cols]
    return out


def resolve_weights(
    cells: pd.DataFrame,
    share_flat: np.ndarray,
    slope_flat: np.ndarray,
    slope_available_flat: np.ndarray,
    province_index: dict[str, int],
    ecoprovince_index: dict[str, int],
    covered: set[str],
) -> pd.DataFrame:
    """Resolve the managed share and slope share on the frame's own attribution."""
    out = cells.copy()
    province = out["province"].astype(str)
    ecoprovince = out["ecoprovince"].astype(str)

    outside_ecoprovince = ecoprovince.eq(UNASSIGNED_ECOPROVINCE).to_numpy()
    no_tenure_coverage = ~province.isin(covered).to_numpy()
    assigned = ~outside_ecoprovince

    province_id = province.map(province_index)
    if province_id.isna().any():
        unknown = sorted(set(province[province_id.isna()]))
        raise LandbaseError(f"frame provinces absent from the v2 attribution: {unknown}")
    eco_index = ecoprovince.map(ecoprovince_index)

    province_values = province_id.to_numpy(dtype=np.float64)
    eco_values = eco_index.to_numpy(dtype=np.float64)
    if np.isnan(eco_values[assigned]).any():
        raise LandbaseError("an assigned frame ecoprovince is absent from the RSYC layer")

    key = np.zeros(len(out), dtype=np.int64)
    key[assigned] = (
        province_values[assigned] * 1000 + eco_values[assigned]
    ).astype(np.int64)

    managed_share = np.where(assigned, share_flat[key], np.nan)
    slope_share = np.where(assigned, slope_flat[key], np.nan)
    slope_available = np.where(assigned, slope_available_flat[key], False)

    undefined = assigned & ~no_tenure_coverage & np.isnan(managed_share)
    if undefined.any():
        detail = (
            out.loc[undefined, ["province", "ecoprovince"]]
            .drop_duplicates()
            .to_dict("records")
        )
        raise LandbaseError(
            f"covered frame pairs have no managed share of record: {detail}"
        )
    if (assigned & ~no_tenure_coverage & np.isnan(slope_share)).any():
        raise LandbaseError("covered frame pairs have no slope share of record")

    status = np.full(len(out), STATUS_TENURE_COVERED, dtype=object)
    status[managed_share == 0.0] = STATUS_TENURE_ZERO_SHARE
    status[outside_ecoprovince] = STATUS_OUTSIDE_ECOPROVINCE
    status[no_tenure_coverage] = STATUS_NO_TENURE_COVERAGE

    # No weight is applied where no eligible area is emitted, so the slope
    # share is blank there too rather than implying an applied netdown.
    slope_share = np.where(no_tenure_coverage, np.nan, slope_share)

    out["managed_share"] = managed_share
    out["slope_share_gt30"] = slope_share
    out["slope_stats_available"] = slope_available
    out["coverage_status"] = status
    out["no_tenure_coverage"] = no_tenure_coverage
    out["outside_ecoprovince"] = outside_ecoprovince
    return out


def build_cell_artifact(cells: pd.DataFrame) -> pd.DataFrame:
    """Emit the long per-cell eligible-area frame for every land-base case."""
    frames: list[pd.DataFrame] = []
    for definition in LAND_BASE_CASES:
        base = cells[definition["cells_base_column"]]
        eligible = base * cells["managed_share"]
        slope_share = cells["slope_share_gt30"]
        if definition["slope_threshold_pct"] is not None:
            eligible = eligible * (1.0 - slope_share)
        else:
            slope_share = pd.Series(np.nan, index=cells.index, dtype=np.float64)

        status = cells["coverage_status"].to_numpy()
        weight_source = np.full(len(cells), definition["weight_source"], dtype=object)
        weight_source[status == STATUS_NO_TENURE_COVERAGE] = (
            WEIGHT_SOURCE_NOT_APPLIED_TENURE
        )
        weight_source[status == STATUS_OUTSIDE_ECOPROVINCE] = (
            WEIGHT_SOURCE_NOT_APPLIED_ECOPROVINCE
        )

        case = pd.DataFrame(
            {
                "block_id": cells["block_id"].to_numpy(dtype=np.int64),
                "cell_row": cells["cell_row"].to_numpy(dtype=np.int32),
                "cell_col": cells["cell_col"].to_numpy(dtype=np.int32),
                "province": cells["province"].to_numpy(),
                "ecoprovince": cells["ecoprovince"].to_numpy(),
                "screen_case": definition["screen_case"],
                "base_area_basis": definition["base_area_basis"],
                "frame_area_ha": cells["area_ha"].to_numpy(dtype=np.float64),
                "screened_merchantable_ha": base.to_numpy(dtype=np.float64),
                "managed_share": cells["managed_share"].to_numpy(dtype=np.float64),
                "slope_share_gt30": slope_share.to_numpy(dtype=np.float64),
                "eligible_area_ha": eligible.to_numpy(dtype=np.float64),
                "coverage_status": cells["coverage_status"].to_numpy(),
                "weight_source": weight_source,
                "species_weight_source": cells["weight_source"].to_numpy(),
                "frame_weight_fallback": cells["weight_fallback"].to_numpy(dtype=bool),
                "slope_stats_available": cells["slope_stats_available"].to_numpy(
                    dtype=bool
                ),
                "no_tenure_coverage": cells["no_tenure_coverage"].to_numpy(dtype=bool),
                "outside_ecoprovince": cells["outside_ecoprovince"].to_numpy(dtype=bool),
                "legal_thlb": False,
                "model_estimate": True,
                "sensitivity_only": True,
                "national_claim": False,
                "policy_grade": False,
                "supply_total_published": False,
            }
        )
        frames.append(case)

    artifact = pd.concat(frames, ignore_index=True)
    artifact["screen_case"] = pd.Categorical(
        artifact["screen_case"],
        categories=[definition["screen_case"] for definition in LAND_BASE_CASES],
        ordered=True,
    )
    artifact["_order"] = artifact["screen_case"].map(CASE_ORDER)
    artifact = (
        artifact.sort_values(["cell_row", "cell_col", "_order"])
        .drop(columns="_order")
        .reset_index(drop=True)
    )
    return artifact[list(CELL_ARTIFACT_COLUMNS)]


def build_province_table(
    artifact: pd.DataFrame,
    published: dict[str, pd.Series],
    decomposition: dict[str, dict[str, dict[str, float]]],
) -> pd.DataFrame:
    """Roll the per-cell eligible area up to province with coverage and deltas."""
    rows: list[dict[str, Any]] = []
    for definition in LAND_BASE_CASES:
        case = definition["screen_case"]
        subset = artifact[artifact["screen_case"] == case]
        for province, group in subset.groupby("province", observed=True):
            eligible = group["eligible_area_ha"]
            frame_area = float(group["frame_area_ha"].sum())
            screened = float(group["screened_merchantable_ha"].sum())
            status_counts = group["coverage_status"].value_counts()
            parts = decomposition[case][province]
            published_area = published[case].get(province, np.nan)
            delta = published_area - float(eligible.sum(min_count=1))
            rows.append(
                {
                    "province": province,
                    "screen_case": case,
                    "screen_label": definition["label"],
                    "base_area_basis": definition["base_area_basis"],
                    "frame_gross_treed_ha": frame_area,
                    "screened_merchantable_ha": screened,
                    "eligible_area_ha": float(eligible.sum(min_count=1)),
                    "eligible_share_of_frame_treed": (
                        float(eligible.sum(min_count=1)) / frame_area
                        if frame_area > 0 and eligible.notna().any()
                        else np.nan
                    ),
                    "coverage_status": (
                        STATUS_NO_TENURE_COVERAGE
                        if bool(group["no_tenure_coverage"].all())
                        else STATUS_TENURE_COVERED
                    ),
                    "cells": len(group),
                    "cells_tenure_covered": int(status_counts.get(STATUS_TENURE_COVERED, 0)),
                    "cells_tenure_zero_share": int(
                        status_counts.get(STATUS_TENURE_ZERO_SHARE, 0)
                    ),
                    "cells_outside_ecoprovince": int(
                        status_counts.get(STATUS_OUTSIDE_ECOPROVINCE, 0)
                    ),
                    "no_tenure_coverage_area_ha": float(
                        group.loc[group["no_tenure_coverage"], "frame_area_ha"].sum()
                    ),
                    "outside_ecoprovince_area_ha": float(
                        group.loc[group["outside_ecoprovince"], "frame_area_ha"].sum()
                    ),
                    "tenure_zero_share_area_ha": float(
                        group.loc[
                            group["coverage_status"] == STATUS_TENURE_ZERO_SHARE,
                            "frame_area_ha",
                        ].sum()
                    ),
                    "slope_stats_missing_area_ha": float(
                        group.loc[~group["slope_stats_available"], "frame_area_ha"].sum()
                    ),
                    "screened_outside_block_frame_ha": parts["screened_outside_frame_ha"],
                    "published_area_ha": published_area,
                    "delta_vs_published_ha": delta,
                    "delta_cause_outside_block_frame_ha": parts["outside_block_frame_ha"],
                    "delta_cause_outside_ecoprovince_ha": parts["outside_ecoprovince_ha"],
                    "delta_cause_base_area_basis_ha": parts["base_area_basis_ha"],
                    "delta_cause_residual_ha": (
                        delta
                        - parts["outside_block_frame_ha"]
                        - parts["outside_ecoprovince_ha"]
                        - parts["base_area_basis_ha"]
                    ),
                    "legal_thlb": False,
                    "model_estimate": True,
                    "sensitivity_only": True,
                    "national_claim": False,
                    "policy_grade": False,
                    "supply_total_published": False,
                    "notes": (
                        "per-block screen joined to the national block frame; "
                        "screening proxy, not legal THLB"
                    ),
                }
            )
    frame = pd.DataFrame(rows)
    frame["_order"] = frame["screen_case"].map(CASE_ORDER)
    return (
        frame.sort_values(["province", "_order"])
        .drop(columns="_order")
        .reset_index(drop=True)
    )


def label_reproduced_v2(reproduced: pd.DataFrame) -> pd.DataFrame:
    """Return the reproduced v2 table with the five evidence labels appended.

    The labels go on the emitted table itself.  ``build_operable_proxy_v3.
    load_v2_cases`` requires a superset of the v2 columns and then selects the
    subset it uses, so the extra label columns do not change what the v3
    combination reads; the emitted table is read back through that loader in
    this build, which is what proves it.
    """
    return reproduced.assign(
        model_estimate=True,
        sensitivity_only=True,
        national_claim=False,
        policy_grade=False,
        supply_total_published=False,
    )


def build_ecoprovince_table(artifact: pd.DataFrame) -> pd.DataFrame:
    """Roll the per-cell eligible area up to province x ecoprovince."""
    grouped = (
        artifact.groupby(
            ["province", "ecoprovince", "screen_case"], observed=True, dropna=False
        )
        .agg(
            cells=("eligible_area_ha", "size"),
            frame_gross_treed_ha=("frame_area_ha", "sum"),
            screened_merchantable_ha=("screened_merchantable_ha", "sum"),
            eligible_area_ha=("eligible_area_ha", lambda values: values.sum(min_count=1)),
            managed_share=("managed_share", "first"),
            slope_share_gt30=("slope_share_gt30", "first"),
            coverage_status=("coverage_status", "first"),
            slope_stats_available=("slope_stats_available", "first"),
            legal_thlb=("legal_thlb", "first"),
            model_estimate=("model_estimate", "first"),
            sensitivity_only=("sensitivity_only", "first"),
            national_claim=("national_claim", "first"),
            policy_grade=("policy_grade", "first"),
            supply_total_published=("supply_total_published", "first"),
        )
        .reset_index()
    )
    grouped["_order"] = grouped["screen_case"].map(CASE_ORDER)
    return (
        grouped.sort_values(["province", "ecoprovince", "_order"])
        .drop(columns="_order")
        .reset_index(drop=True)
    )


def validate(
    cells: pd.DataFrame,
    artifact: pd.DataFrame,
    province_table: pd.DataFrame,
    frame_blocks_area_ha: float,
    reproduced_v2_province: pd.DataFrame,
    published_v2_province: pd.DataFrame,
    reproduced_v3_province: pd.DataFrame,
    published_v3_province: pd.DataFrame,
    attribution: dict[str, Any],
    published_v2_summary: dict[str, Any],
) -> dict[str, Any]:
    """Check every invariant the filter promises and return the check table."""
    checks: dict[str, Any] = {}

    checks["frame_area_conserved"] = {
        "frame_area_ha": float(cells["area_ha"].sum()),
        "block_frame_area_ha": frame_blocks_area_ha,
        "abs_diff_ha": abs(float(cells["area_ha"].sum()) - frame_blocks_area_ha),
    }
    checks["frame_area_conserved"]["pass"] = (
        checks["frame_area_conserved"]["abs_diff_ha"] <= 1e-6
    )

    per_case = artifact.groupby("screen_case", observed=True).size()
    checks["every_frame_cell_once_per_case"] = {
        "cells": len(cells),
        "rows_per_case": {str(key): int(value) for key, value in per_case.items()},
    }
    checks["every_frame_cell_once_per_case"]["pass"] = bool(
        (per_case == len(cells)).all() and len(per_case) == len(LAND_BASE_CASES)
    )

    screened_le_frame = bool(
        (
            artifact["screened_merchantable_ha"]
            <= artifact["frame_area_ha"] + 1e-9
        ).all()
    )
    checks["screened_le_frame_area"] = {"pass": screened_le_frame}

    defined = artifact["eligible_area_ha"].notna()
    checks["eligible_le_screened"] = {
        "pass": bool(
            (
                artifact.loc[defined, "eligible_area_ha"]
                <= artifact.loc[defined, "screened_merchantable_ha"] + 1e-9
            ).all()
        )
    }
    checks["no_negative_area"] = {
        "pass": bool(
            (artifact.loc[defined, "eligible_area_ha"] >= 0).all()
            and (artifact["screened_merchantable_ha"] >= 0).all()
        )
    }

    permanent = artifact[artifact["screen_case"] == PERMANENT_EXCLUSION_CASE]
    permanent_defined = permanent["eligible_area_ha"].notna()
    recomputed = (
        permanent.loc[permanent_defined, "frame_area_ha"]
        * permanent.loc[permanent_defined, "managed_share"]
    )
    recompute_gap = float(
        (
            permanent.loc[permanent_defined, "eligible_area_ha"] - recomputed
        ).abs().max()
    )
    checks["permanent_exclusions_applies_no_screen_beyond_the_managed_share"] = {
        "rows": int(permanent_defined.sum()),
        "max_abs_gap_ha": recompute_gap,
        "pass": recompute_gap <= 1e-9,
    }
    checks["permanent_exclusions_eligible_le_frame_area"] = {
        "rows_over_frame_area": int(
            (
                permanent.loc[permanent_defined, "eligible_area_ha"]
                > permanent.loc[permanent_defined, "frame_area_ha"] + 1e-9
            ).sum()
        ),
        "pass": bool(
            (
                permanent.loc[permanent_defined, "eligible_area_ha"]
                <= permanent.loc[permanent_defined, "frame_area_ha"] + 1e-9
            ).all()
        ),
    }
    checks["permanent_exclusions_carries_no_slope_share"] = {
        "pass": bool(permanent["slope_share_gt30"].isna().all()),
    }

    blank_status = artifact["coverage_status"].isin(
        [STATUS_NO_TENURE_COVERAGE, STATUS_OUTSIDE_ECOPROVINCE]
    )
    checks["uncovered_area_never_zeroed"] = {
        "rows": int(blank_status.sum()),
        "zero_eligible_rows": int(
            (artifact.loc[blank_status, "eligible_area_ha"] == 0).sum()
        ),
        "pass": bool(artifact.loc[blank_status, "eligible_area_ha"].isna().all()),
    }
    zero_eligible = artifact["eligible_area_ha"] == 0
    zero_with_screened = zero_eligible & (artifact["screened_merchantable_ha"] > 0)
    checks["zero_share_rows_are_labelled"] = {
        "zero_eligible_rows": int(zero_eligible.sum()),
        "zero_eligible_rows_with_screened_area": int(zero_with_screened.sum()),
        "pass": bool(
            (
                artifact.loc[zero_with_screened, "coverage_status"]
                == STATUS_TENURE_ZERO_SHARE
            ).all()
        ),
    }
    checks["legal_thlb_never_true"] = {
        "true_rows": int(artifact["legal_thlb"].sum()),
        "pass": bool(~artifact["legal_thlb"].any()),
    }
    checks["outside_ecoprovince_never_filled"] = {
        "rows": int(artifact["outside_ecoprovince"].sum()),
        "pass": bool(
            artifact.loc[artifact["outside_ecoprovince"], "managed_share"].isna().all()
            and artifact.loc[artifact["outside_ecoprovince"], "slope_share_gt30"]
            .isna()
            .all()
        ),
    }
    checks["no_tenure_coverage_provinces"] = {
        "provinces": sorted(
            set(
                artifact.loc[artifact["no_tenure_coverage"], "province"].astype(str)
            )
        ),
    }
    checks["no_tenure_coverage_provinces"]["pass"] = (
        checks["no_tenure_coverage_provinces"]["provinces"] == ["NU", "PE"]
    )

    checks["attribution_matches_published_v2"] = {
        "blocks_filled_by_nearest_province": attribution["province_fill"],
        "published_blocks_filled_by_nearest_province": published_v2_summary[
            "validation"
        ]["blocks_filled_by_nearest_province"],
        "blocks_filled_by_nearest_ecodistrict": attribution["district_fill"],
        "published_blocks_filled_by_nearest_ecodistrict": published_v2_summary[
            "validation"
        ]["blocks_filled_by_nearest_ecodistrict"],
    }
    checks["attribution_matches_published_v2"]["pass"] = (
        attribution["province_fill"]
        == published_v2_summary["validation"]["blocks_filled_by_nearest_province"]
        and attribution["district_fill"]
        == published_v2_summary["validation"]["blocks_filled_by_nearest_ecodistrict"]
    )

    v2_reproduced = reproduced_v2_province.set_index(
        ["province", "screen_case"]
    )["operable_proxy_ha"]
    v2_published = published_v2_province.set_index(["province", "screen_case"])[
        "operable_proxy_ha"
    ]
    if not v2_reproduced.index.equals(v2_published.index):
        raise LandbaseError("the reproduced v2 province table has a different index")
    v2_diff = float((v2_reproduced - v2_published).abs().max())
    checks["reproduces_published_v2"] = {
        "max_abs_diff_ha": v2_diff,
        "pass": v2_diff <= 1e-6,
    }

    v3_reproduced = reproduced_v3_province.assign(
        v2_case=lambda frame: frame["v2_case"].astype(str),
        slope_case=lambda frame: frame["slope_case"].astype(str),
    ).set_index(["province", "v2_case", "slope_case"])["remaining_operable_ha"]
    v3_published = published_v3_province.assign(
        v2_case=lambda frame: frame["v2_case"].astype(str),
        slope_case=lambda frame: frame["slope_case"].astype(str),
    ).set_index(["province", "v2_case", "slope_case"])["remaining_operable_ha"]
    if not v3_reproduced.index.equals(v3_published.index):
        raise LandbaseError("the reproduced v3 province table has a different index")
    v3_diff = float((v3_reproduced - v3_published).abs().max())
    checks["reproduces_published_v3"] = {
        "max_abs_diff_ha": v3_diff,
        "pass": v3_diff <= 1e-6,
    }

    residual = province_table["delta_cause_residual_ha"]
    undefined_delta = province_table["delta_vs_published_ha"].isna()
    checks["delta_defined_exactly_where_published_is_defined"] = {
        "undefined_rows": int(undefined_delta.sum()),
        "pass": bool((residual.isna() == undefined_delta).all()),
    }
    residual_max = float(residual.abs().max(skipna=True)) if residual.notna().any() else 0.0
    checks["delta_decomposition_closes"] = {
        "max_abs_residual_ha": residual_max,
        "pass": residual_max <= 1e-3,
    }

    checks["all_checks_pass"] = all(
        value.get("pass", False)
        for key, value in checks.items()
        if isinstance(value, dict) and "pass" in value
    )
    return checks


def render_report(
    summary: dict[str, Any],
    province_table: pd.DataFrame,
    checks: dict[str, Any],
) -> str:
    lines: list[str] = []
    lines.append("# National block-frame land base (P10.2)")
    lines.append("")
    lines.append(
        f"Generated {summary['generated_at_utc']} by `{summary['command']}` "
        f"in {summary['runtime_seconds']:.1f} s."
    )
    lines.append("")
    lines.append(
        f"Evidence label: `{EVIDENCE_LABEL}`. This is a screening proxy. It is not "
        "a legal timber harvesting landbase, not an AAC landbase, not an "
        "operability model, and not a national supply claim. Every row carries "
        "`legal_thlb = false`."
    )
    lines.append("")
    lines.append("## 1. What is built")
    lines.append("")
    lines.append(
        "The v2/v3 operable screens reduce every 990 m block to a "
        "province/ecoprovince aggregate and discard the block. This build runs "
        "the same raster work, keeps the block, and joins the result to "
        "`national_block_frame_v1`. The land base of record is "
        f"`{PERMANENT_EXCLUSION_CASE}`; the two screen cases are kept as "
        "labelled alternatives and are not deleted."
    )
    lines.append("")
    lines.append("| case | role | base area | slope screen |")
    lines.append("| --- | --- | --- | --- |")
    for definition in LAND_BASE_CASES:
        role = {
            PERMANENT_EXCLUSION_CASE: "land base of record",
            DEFAULT_CASE: "alternative",
            ALTERNATIVE_CASE: "alternative",
        }[definition["screen_case"]]
        slope = (
            "none"
            if definition["slope_threshold_pct"] is None
            else f"> {definition['slope_threshold_pct']:.0f} % removed"
        )
        lines.append(
            f"| `{definition['screen_case']}` | {role} | "
            f"`{definition['base_area_basis']}` | {slope} |"
        )
    lines.append("")
    lines.append(
        "`permanent_exclusions` applies **only permanent exclusions**: the block "
        "frame's own SCANFI treed area (land-cover classes 5/6/7) times the "
        "managed share, which is the existing `build_managed_landbase` "
        "construction — 2016 tenure union minus CPCAD — expressed per province "
        "and ecoprovince. Age, height, biomass, crown closure, 2020 burn status, "
        "road distance and slope are **not** applied and are not part of the "
        "land base. No netdown is invented."
    )
    lines.append("")
    lines.append("## 2. National totals")
    lines.append("")
    lines.append("| quantity | value |")
    lines.append("| --- | --- |")
    for key, value in summary["national"].items():
        lines.append(f"| {key} | {value} |")
    lines.append("")
    lines.append("## 3. Per-province eligible area and coverage")
    lines.append("")
    for definition in LAND_BASE_CASES:
        case = definition["screen_case"]
        subset = province_table[province_table["screen_case"] == case]
        lines.append(f"### 3.{LAND_BASE_CASES.index(definition) + 1} `{case}`")
        lines.append("")
        lines.append(f"Base area: `{definition['base_area_basis']}`.")
        lines.append("")
        lines.append(
            "| province | frame treed ha | base area ha | eligible ha | coverage | "
            "no-tenure ha | outside-ecoprovince ha | zero-share ha |"
        )
        lines.append("| --- | --- | --- | --- | --- | --- | --- | --- |")
        for row in subset.itertuples():
            lines.append(
                f"| {row.province} | {row.frame_gross_treed_ha:,.2f} | "
                f"{row.screened_merchantable_ha:,.2f} | "
                f"{row.eligible_area_ha:,.2f} | {row.coverage_status} | "
                f"{row.no_tenure_coverage_area_ha:,.2f} | "
                f"{row.outside_ecoprovince_area_ha:,.2f} | "
                f"{row.tenure_zero_share_area_ha:,.2f} |"
            )
        lines.append("")
    lines.append("## 4. Deltas against the published province tables")
    lines.append("")
    lines.append(
        "| province | case | published ha | eligible ha | delta ha | "
        "outside block frame ha | outside ecoprovince ha | base-area basis ha | "
        "residual ha |"
    )
    lines.append("| --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    for row in province_table.itertuples():
        lines.append(
            f"| {row.province} | {row.screen_case} | {row.published_area_ha:,.2f} | "
            f"{row.eligible_area_ha:,.2f} | {row.delta_vs_published_ha:,.2f} | "
            f"{row.delta_cause_outside_block_frame_ha:,.2f} | "
            f"{row.delta_cause_outside_ecoprovince_ha:,.2f} | "
            f"{row.delta_cause_base_area_basis_ha:,.2f} | "
            f"{row.delta_cause_residual_ha:,.6f} |"
        )
    lines.append("")
    lines.append(
        "The published figure of `v2_core30` and `v3_core30` is the published "
        "v2/v3 province table; the published figure of "
        f"`{PERMANENT_EXCLUSION_CASE}` is the published managed-landbase proxy "
        "(`managed_landbase_province_summary.csv`, tenure union minus CPCAD). "
        "The three delta causes are exact decompositions, not estimates: the "
        "published figure sums every block on the screen grid, this build sums "
        "only blocks that exist in the block frame, only cells whose frame "
        "ecoprovince is assigned, and — for the permanent-exclusion case — the "
        "block frame's own treed area instead of the screen grid's. The "
        "residual is floating-point summation order."
    )
    lines.append("")
    lines.append("## 5. Validation")
    lines.append("")
    lines.append("| check | result | detail |")
    lines.append("| --- | --- | --- |")
    for key, value in checks.items():
        if not isinstance(value, dict):
            continue
        detail = {k: v for k, v in value.items() if k != "pass"}
        lines.append(
            f"| {key} | {'PASS' if value.get('pass') else 'FAIL'} | "
            f"`{json.dumps(detail, default=str)}` |"
        )
    lines.append("")
    lines.append("## 6. Gaps")
    lines.append("")
    for gap in GAPS:
        lines.append(f"- **{gap['gap_id']}** ({gap['scope']}, {gap['status']}). {gap['detail']} {gap['effect']}")
    lines.append("")
    lines.append("## 7. Caveats")
    lines.append("")
    for caveat in summary["caveats"]:
        lines.append(f"- {caveat}")
    lines.append("")
    return "\n".join(lines)


def write_outputs(
    args: argparse.Namespace,
    artifact: pd.DataFrame,
    province_table: pd.DataFrame,
    ecoprovince_table: pd.DataFrame,
    reproduced_v2_bytes: bytes,
    summary: dict[str, Any],
    report: str,
) -> dict[str, Any]:
    out_dir = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    artifact.to_parquet(
        out_dir / "national_block_landbase_cells.parquet",
        index=False,
        compression="zstd",
    )
    province_table.to_csv(
        out_dir / "national_block_landbase_by_province.csv", index=False
    )
    ecoprovince_table.to_csv(
        out_dir / "national_block_landbase_by_province_ecoprovince.csv", index=False
    )
    (out_dir / REPRODUCED_V2_NAME).write_bytes(reproduced_v2_bytes)
    (out_dir / "summary.json").write_text(
        json.dumps(summary, indent=2, default=str) + "\n", encoding="utf-8"
    )
    (out_dir / "NATIONAL_BLOCK_LANDBASE_REPORT.md").write_text(report, encoding="utf-8")

    outputs = [
        "national_block_landbase_cells.parquet",
        "national_block_landbase_by_province.csv",
        "national_block_landbase_by_province_ecoprovince.csv",
        REPRODUCED_V2_NAME,
        "summary.json",
        "NATIONAL_BLOCK_LANDBASE_REPORT.md",
    ]
    manifest = {
        "schema_version": SCHEMA_VERSION,
        "artifact": ARTIFACT,
        "generated_at_utc": summary["generated_at_utc"],
        "git_commit": summary["git_commit"],
        "evidence_label": EVIDENCE_LABEL,
        "legal_thlb": False,
        "land_base_case": PERMANENT_EXCLUSION_CASE,
        "default_screen_case": DEFAULT_CASE,
        "validation": summary["validation"],
        "outputs": [
            {
                "path": name,
                "size_bytes": (out_dir / name).stat().st_size,
                "sha256": sha256(out_dir / name),
            }
            for name in outputs
        ],
    }
    (out_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2, default=str) + "\n", encoding="utf-8"
    )
    return manifest


def stage_reproduced_v2(reproduced: pd.DataFrame) -> tuple[bytes, pd.DataFrame]:
    """Return the emitted reproduction CSV bytes and its v3-loader read-back.

    The emitted table carries the five evidence labels, so the file that is read
    back here is exactly what the artifact will hold.  Reading it through the
    published ``build_operable_proxy_v3.load_v2_cases`` proves the loader
    accepts the labelled table and yields the same numbers.  The file is staged
    outside the artifact directory so the validation gate still runs before any
    output is written.
    """
    with tempfile.TemporaryDirectory(prefix="landbase_reproduced_v2_") as staging:
        path = Path(staging) / REPRODUCED_V2_NAME
        label_reproduced_v2(reproduced).to_csv(path, index=False)
        return path.read_bytes(), v3.load_v2_cases(path, by_ecoprovince=True)


def main() -> int:
    args = parse_args()
    start = time.time()
    helper_args = build_helper_args(args)
    grid = v1.build_grid(helper_args)
    out_dir = args.out_dir

    attribution = build_attribution(helper_args, grid)
    print(
        f"grid {grid['block_rows']} x {grid['block_cols']} blocks; "
        f"nearest-unit fills {attribution['province_fill']:,} / "
        f"{attribution['district_fill']:,}",
        flush=True,
    )

    burn_geometries, nbac_metadata = v2.load_nbac_geometries(
        helper_args.nbac, grid["crs"]
    )
    print(
        f"NBAC {nbac_metadata['features']} polygons, years={nbac_metadata['years']}",
        flush=True,
    )

    road_presence, nrn_layers = v2.block_road_presence(helper_args.nrn_dir, grid)
    road_distance_m = distance_transform_edt(
        road_presence == 0, sampling=(v1.BLOCK_M, v1.BLOCK_M)
    )
    del road_presence
    print(f"NRN {len(nrn_layers)} province bundles", flush=True)

    counts, pixel_totals = scan_blocks(
        helper_args, grid, burn_geometries, args.workers
    )
    print(f"scanned {pixel_totals[v2.V2_CASE_INDEX['treed']]:,} treed pixels", flush=True)

    managed, _managed_summary, covered = v1.load_managed_shares(helper_args)
    unit_frame = v2.build_unit_frame(
        counts,
        attribution["province_ids"],
        attribution["ecoprovince_ids"],
        attribution["ecoprovinces"],
        attribution["province_names"],
        road_distance_m,
        managed,
        covered,
    )
    reproduced_v2_ecoprovince, reproduced_v2_province = v2.build_outputs(unit_frame)
    print(
        "reproduced v2 by-ecoprovince "
        f"({len(reproduced_v2_ecoprovince)} rows, {len(unit_frame)} units)",
        flush=True,
    )

    reproduced_v2_bytes, reproduced_v2_frame = stage_reproduced_v2(
        reproduced_v2_ecoprovince
    )
    slope_shares, _overlay = v3.load_slope_shares(
        args.slope_dir / "slope_operable_overlay.csv"
    )
    combined = v3.combine_v3_cases(reproduced_v2_frame, slope_shares)
    reproduced_v3_province = v3.build_province_table(combined)

    province_index = {
        name: index for index, name in attribution["province_names"].items()
    }
    ecoprovince_index = {
        str(row.ecoprovince): int(row.ecoprovince_index)
        for row in attribution["ecoprovinces"].itertuples()
    }
    if len(ecoprovince_index) != len(attribution["ecoprovinces"]):
        raise LandbaseError("ecoprovince names are not unique in the RSYC layer")

    share_flat, slope_flat, slope_available_flat = build_key_tables(
        unit_frame, slope_shares, province_index, ecoprovince_index
    )

    screened_ha = screened_core30_block_ha(counts, road_distance_m)
    treed_ha = treed_block_ha(counts)
    cells = load_frame_cells(args.frame_dir / "cells.parquet")
    cells = attach_block_screen(cells, screened_ha, grid)
    print(f"joined {len(cells):,} frame cells", flush=True)

    cells = resolve_weights(
        cells,
        share_flat,
        slope_flat,
        slope_available_flat,
        province_index,
        ecoprovince_index,
        covered,
    )
    artifact = build_cell_artifact(cells)
    print(f"built {len(artifact):,} eligible-area rows", flush=True)

    published_v2_province = pd.read_csv(
        args.published_v2_dir / "operable_proxy_v2_by_province.csv"
    )
    published_v3_province = pd.read_csv(
        args.published_v3_dir / "operable_v3_by_province.csv"
    )
    published_v2_summary = json.loads(
        (args.published_v2_dir / "operable_proxy_v2_summary.json").read_text(
            encoding="utf-8"
        )
    )
    published_managed_province = pd.read_csv(
        args.managed_dir / "managed_landbase_province_summary.csv"
    ).set_index("province")["managed_proxy_ha"]
    published = {
        ALTERNATIVE_CASE: published_v2_province[
            published_v2_province["screen_case"] == "screen_core30"
        ].set_index("province")["operable_proxy_ha"],
        DEFAULT_CASE: published_v3_province[
            (published_v3_province["v2_case"] == "core30")
            & (published_v3_province["slope_case"] == "gt30")
        ].set_index("province")["remaining_operable_ha"],
        PERMANENT_EXCLUSION_CASE: published_managed_province,
    }

    decomposition = build_decomposition(
        cells,
        {SCREENED_BASE_COLUMN: screened_ha, FRAME_TREED_BASE_COLUMN: treed_ha},
        attribution,
        share_flat,
        slope_flat,
        grid,
    )

    province_table = build_province_table(artifact, published, decomposition)
    ecoprovince_table = build_ecoprovince_table(artifact)

    frame_blocks_area_ha = float(
        pd.read_parquet(
            args.frame_dir / "blocks.parquet", columns=["area_ha"]
        )["area_ha"].sum()
    )
    checks = validate(
        cells,
        artifact,
        province_table,
        frame_blocks_area_ha,
        reproduced_v2_province,
        published_v2_province,
        reproduced_v3_province,
        published_v3_province,
        attribution,
        published_v2_summary,
    )
    if not checks["all_checks_pass"]:
        quarantine_output_dir(out_dir, label="land-base filter")
        raise LandbaseError(f"validation failed: {json.dumps(checks, default=str)}")

    summary = build_summary(
        args,
        grid,
        cells,
        artifact,
        province_table,
        checks,
        nbac_metadata,
        nrn_layers,
        time.time() - start,
    )
    report = render_report(summary, province_table, checks)
    manifest = write_outputs(
        args,
        artifact,
        province_table,
        ecoprovince_table,
        reproduced_v2_bytes,
        summary,
        report,
    )
    print(
        f"wrote {len(manifest['outputs'])} artifacts to {out_dir} "
        f"in {time.time() - start:.1f} s",
        flush=True,
    )
    return 0


def build_decomposition(
    cells: pd.DataFrame,
    block_base_ha: dict[str, np.ndarray],
    attribution: dict[str, Any],
    share_flat: np.ndarray,
    slope_flat: np.ndarray,
    grid: dict[str, Any],
) -> dict[str, dict[str, dict[str, float]]]:
    """Decompose the published-minus-eligible delta into its exact causes.

    ``block_base_ha`` maps a land-base case's ``cells_base_column`` to the
    per-block base area on the screen grid.  The published figure sums every
    block on the screen grid; the emitted eligible area sums only the block-frame
    cells, only the cells whose frame ecoprovince is assigned, and — for the
    ``permanent_exclusions`` case — the frame's own treed area rather than the
    screen grid's.  Each of those is one named cause, and they are exact.
    """
    province_ids = attribution["province_ids"]
    ecoprovince_ids = attribution["ecoprovince_ids"]
    province_names = attribution["province_names"]
    key = province_ids.astype(np.int64) * 1000 + ecoprovince_ids.astype(np.int64)

    rows = cells["cell_row"].to_numpy(dtype=np.int64)
    cols = cells["cell_col"].to_numpy(dtype=np.int64)
    frame_mask = np.zeros(grid["shape"], dtype=bool)
    frame_mask[rows, cols] = True
    assigned_mask = frame_mask.copy()
    assigned_mask[
        rows[cells["outside_ecoprovince"].to_numpy()],
        cols[cells["outside_ecoprovince"].to_numpy()],
    ] = False

    block_share = share_flat[key]
    block_slope = slope_flat[key]

    decomposition: dict[str, dict[str, dict[str, float]]] = {}
    for definition in LAND_BASE_CASES:
        case = definition["screen_case"]
        base_column = definition["cells_base_column"]
        base_ha = block_base_ha[base_column]
        # A block with no base area contributes nothing whatever its share, so
        # the empty blocks must not poison a province sum with 0 x NaN.  A block
        # that does carry base area keeps its NaN share, which is how an
        # uncovered jurisdiction stays blank instead of becoming a silent zero.
        weight_share = np.where(base_ha > 0, block_share, 0.0)
        weight_slope = np.where(base_ha > 0, block_slope, 0.0)
        slope_factor = (
            1.0 - weight_slope
            if definition["slope_threshold_pct"] is not None
            else np.ones_like(weight_share)
        )
        weight = base_ha * weight_share * slope_factor

        # The emitted eligible area of an assigned cell is the frame's own base
        # area, which differs from the screen grid's block area only when the
        # case reads the frame treed area instead of the screen block area.
        # Both sides are summed the same way, so an uncovered jurisdiction is
        # blank on every cause instead of being blank on some of them.
        cell_base_ha = cells[base_column].to_numpy(dtype=np.float64)
        cell_weight = np.zeros(grid["shape"], dtype=np.float64)
        cell_weight[rows, cols] = np.where(
            cells["outside_ecoprovince"].to_numpy(),
            0.0,
            cell_base_ha * weight_share[rows, cols] * slope_factor[rows, cols],
        )

        full = province_totals(province_ids, weight, province_names)
        in_frame = province_totals(province_ids, weight * frame_mask, province_names)
        in_assigned = province_totals(
            province_ids, weight * assigned_mask, province_names
        )
        on_frame_base = province_totals(province_ids, cell_weight, province_names)
        screened_outside = province_totals(
            province_ids, base_ha * (~frame_mask), province_names
        )
        decomposition[case] = {
            province: {
                "outside_block_frame_ha": full[province] - in_frame[province],
                "outside_ecoprovince_ha": in_frame[province] - in_assigned[province],
                "base_area_basis_ha": in_assigned[province] - on_frame_base[province],
                "screened_outside_frame_ha": screened_outside[province],
            }
            for province in province_names.values()
        }
    return decomposition


def build_summary(
    args: argparse.Namespace,
    grid: dict[str, Any],
    cells: pd.DataFrame,
    artifact: pd.DataFrame,
    province_table: pd.DataFrame,
    checks: dict[str, Any],
    nbac_metadata: dict[str, Any],
    nrn_layers: list[dict[str, Any]],
    runtime_seconds: float,
) -> dict[str, Any]:
    national: dict[str, Any] = {
        "frame_gross_treed_ha": float(cells["area_ha"].sum()),
        "frame_cells": len(cells),
        "screened_merchantable_ha": float(cells["screened_merchantable_ha"].sum()),
        "outside_ecoprovince_area_ha": float(
            cells.loc[cells["outside_ecoprovince"], "area_ha"].sum()
        ),
        "no_tenure_coverage_area_ha": float(
            cells.loc[cells["no_tenure_coverage"], "area_ha"].sum()
        ),
        "tenure_zero_share_area_ha": float(
            cells.loc[
                cells["coverage_status"] == STATUS_TENURE_ZERO_SHARE, "area_ha"
            ].sum()
        ),
    }
    for definition in LAND_BASE_CASES:
        case = definition["screen_case"]
        subset = artifact[artifact["screen_case"] == case]
        national[f"eligible_{case}_ha"] = float(
            subset["eligible_area_ha"].sum(min_count=1)
        )

    return {
        "product": ARTIFACT,
        "status": "screening_proxy",
        "evidence_label": EVIDENCE_LABEL,
        "generated_at_utc": utc_now(),
        "runtime_seconds": runtime_seconds,
        "git_commit": git_commit(),
        "command": " ".join(sys.argv),
        "default_screen_case": DEFAULT_CASE,
        "alternative_screen_case": ALTERNATIVE_CASE,
        "land_base_case": PERMANENT_EXCLUSION_CASE,
        "grid": {
            "block_rows": grid["block_rows"],
            "block_cols": grid["block_cols"],
            "block_m": v1.BLOCK_M,
            "pixel_ha": v1.PIXEL_HA,
            "block_transform": str(grid["block_transform"]),
        },
        "screen_cases": [dict(definition) for definition in LAND_BASE_CASES],
        "national": national,
        "coverage": {
            "no_tenure_coverage_provinces": sorted(
                set(cells.loc[cells["no_tenure_coverage"], "province"].astype(str))
            ),
            "outside_ecoprovince_cells": int(cells["outside_ecoprovince"].sum()),
            "tenure_zero_share_cells": int(
                (cells["coverage_status"] == STATUS_TENURE_ZERO_SHARE).sum()
            ),
        },
        "by_province": province_table.to_dict("records"),
        "validation": checks,
        "inputs": {
            "nbac_2020": nbac_metadata,
            "nrn_layers": nrn_layers,
        },
        "gaps": [dict(gap) for gap in GAPS],
        "caveats": [
            "Screening proxy only; legal_thlb is false on every row.",
            (
                "No netdown is invented: an uncovered jurisdiction or an "
                "outside-ecoprovince cell is blank, never zero."
            ),
            (
                "The slope adjustment is the published 960 m ecoprovince overlay, "
                "not a per-block slope classification."
            ),
            (
                "The private-land exclusion is tenure-derived, not "
                "ownership-derived: no ownership or private-land layer exists "
                "anywhere in the repository."
            ),
            (
                "Access is unpriced: no road construction, maintenance or haul "
                "economics exist in the scheduler, so every supply figure "
                "computed on this land base is an upper bound."
            ),
            "No supply total, no AAC, no annualization, and no national claim.",
        ],
    }


if __name__ == "__main__":
    raise SystemExit(main())
