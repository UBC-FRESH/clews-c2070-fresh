#!/usr/bin/env python3
"""Forest envelope inside one non-BC management unit, on the national tile model.

The envelope is NOT a THLB and NOT harvestable area.  It is, exactly as in
/tmp/opencode/national_envelope/measure_national.py:

    envelope = SCANFI treed pixel (landcover 5/6/7)
               minus CPCAD protected and conserved areas
               minus Map of Forest Management classes 20/31/32/33/40/50

restricted to the pixels whose centre falls inside one management unit polygon.

Nothing here re-implements the proven machinery.  The pixel-centre grid, the
per-pixel four-corner shoelace area, the CRS handling, the CPCAD burn, the MF
nearest-cell sampler and the subcell reconstruction are all called from
/tmp/opencode/tsa6_bias/measure.py (as `proven`) and
/tmp/opencode/national_envelope/measure_national.py (as `national`).  The only
local addition is one extra pixel-centre mask - the unit polygon - applied on
top of the committed subcell mask, plus the per-unit aggregation.

Load-bearing facts this script encodes:

  * The tile raster CRS is NAD83 Canada Lambert with latitude_of_origin = 0, NOT
    EPSG:3978.  Rasters are sampled in the raster's own WKT.
  * `rectangle_bounds_epsg3978` and the rebuilt subcell polygons are in
    EPSG:3978 - the geometry CRS.  Tile selection therefore happens in
    EPSG:3978; the pixel-centre burn happens in the raster WKT.
  * Areas are equal-area per-pixel shoelace (EPSG:6931), never the native
    0.09 ha/pixel and never the conformal 250,000 ha subcell.
  * Adjacent tile windows overlap by one pixel row/column, so the committed
    subcell polygon is rebuilt and used as the partition - never the window.
  * CPCAD is bbox-filtered before reprojection (national.load_static does this
    once for the whole country); MF is nearest-cell with no interpolation, and
    value 0 is background, not nodata and not an exclusion.

Read-only against every source.  Writes only under /tmp/opencode.
"""

from __future__ import annotations

import argparse
import json
import math
import multiprocessing as mp
import os
import sys
import time
import zlib
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import geopandas as gpd
import numpy as np
import shapely

sys.path.insert(0, "/tmp/opencode/tsa6_bias")
sys.path.insert(0, "/tmp/opencode/national_envelope")
import measure as proven  # the debugged machinery, imported whole
import measure_national as national  # the national envelope, imported whole

REPO = Path("/srv/shared-data/gep/jupyterhub16-projects/clews-c2070-fresh")
OUT_DIR = Path("/tmp/opencode/nonbc_landbase")
RESULTS_DIR = OUT_DIR / "results"
FAILURES_DIR = OUT_DIR / "failures"
NATIONAL_RESULTS_DIR = Path("/tmp/opencode/national_envelope/results")

ONTARIO_SHP = (
    REPO
    / "data/raw/ontario_forest_management_units/shp/LIO-2025-12-11"
    / "FOREST_MANAGEMENT_UNIT.shp"
)
MANITOBA_JSON = (
    REPO
    / "data/raw/manitoba_forest_management_boundaries/manitoba_fmu_v6_features.json"
)

# A tile is treated as wholly inside the unit when the unit covers its whole
# committed subcell polygon, to the tolerance the 6-TSA run used.
FULLY_INSIDE_TOLERANCE = 1e-6
RANDOM_SEED = national.RANDOM_SEED


class UnitMeasurementError(RuntimeError):
    """Raised when an invariant of the unit measurement does not close."""


@dataclass(frozen=True, slots=True)
class UnitSpec:
    """One management unit and the published land-base figures to test against.

    Every published figure carries its document and page/table.  `chosen_ha` is
    the numerator of the harvestable share; the others are recorded so that the
    choice is auditable.
    """

    key: str
    jurisdiction: str
    province_code: str
    unit_code: str
    unit_name: str
    source_path: Path
    where_column: str
    where_value: Any
    expected_epsg: int
    published_area_column: str
    published_area_is_square_metres: bool
    published_gross_ha: float
    published_gross_source: str
    chosen_ha: float
    chosen_label: str
    chosen_source: str
    other_figures: dict[str, Any]


UNITS: dict[str, UnitSpec] = {
    "ON-644": UnitSpec(
        key="ON-644",
        jurisdiction="Ontario",
        province_code="ON",
        unit_code="644",
        unit_name="Kenora Forest",
        source_path=ONTARIO_SHP,
        where_column="FMU_CODE",
        where_value="644",
        expected_epsg=4269,
        published_area_column="SYS_AREA",
        published_area_is_square_metres=True,
        published_gross_ha=1_225_537.0,
        published_gross_source=(
            "FOREST_MANAGEMENT_UNIT.shp row FMU_CODE=644, SYS_AREA 1.225537e10 m2 "
            "(LIO 2025-12-11, OGL Ontario)"
        ),
        chosen_ha=503_771.0,
        chosen_label="Area of managed Crown forest available for timber production",
        chosen_source=(
            "Kenora Forest 2022-2032 FMP, Plan text p.27 (PDF p.38) Table 3 TOTAL "
            "Available 503,771 ha; Table FMP-3 'Page 3 of 3' (Tables PDF p.9) "
            "Available 503,770.8 ha"
        ),
        other_figures={
            "managed_crown_productive_land_base_ha": 577_234.0,
            "managed_crown_productive_source": (
                "Plan text p.27: 'There are 577,234 ha of managed, Crown productive "
                "land base on the Kenora Forest, which includes of 503,771 ha "
                "available for timber production.'"
            ),
            "unavailable_ha": 57_892.2,
            "protection_forest_ha": 15_570.8,
            "total_production_forest_ha": 561_662.9,
            "total_productive_forest_ha": 577_233.8,
            "crown_total_ha_fmp1": 1_137_020.3,
            "managed_owner1_total_ha_fmp1": 1_051_672.9,
            "revised_plan_start_available_ha": 469_447.0,
            "revised_plan_start_source": (
                "Plan text p.405 (PDF p.416): plan start available forest revised to "
                "469,447 ha 'due to increased reserve area' (+34,000 ha of reserves "
                "and AOCs applied for the final plan)"
            ),
            "annual_available_harvest_area_ha_per_year": 4_859.0,
            "annual_aha_trap": (
                "NOT a land base: 'Long-term projected available harvest area (ha)' "
                "4,859 is ha/yr (Plan text p.404-405).  ha/yr divided by ha is "
                "dimensionally wrong and is never used as a numerator."
            ),
        },
    ),
    "ON-490": UnitSpec(
        key="ON-490",
        jurisdiction="Ontario",
        province_code="ON",
        unit_code="490",
        unit_name="Whiskey Jack Forest",
        source_path=ONTARIO_SHP,
        where_column="FMU_CODE",
        where_value="490",
        expected_epsg=4269,
        published_area_column="SYS_AREA",
        published_area_is_square_metres=True,
        published_gross_ha=1_062_909.0,
        published_gross_source=(
            "FOREST_MANAGEMENT_UNIT.shp row FMU_CODE=490, SYS_AREA 1.062909e10 m2 "
            "(LIO 2025-12-11, OGL Ontario)"
        ),
        chosen_ha=196_134.0,
        chosen_label="Area of managed Crown forest available for timber production",
        chosen_source=(
            "Whiskey Jack Forest 2024-2034 FMP, Plan text p.27 (PDF p.36): "
            "'738,249 ha of Managed, Crown productive land base ... which includes "
            "of 196,134 ha available for timber production'; Table FMP-3 "
            "'Page 5 of 20' (Tables PDF p.7) Available 196,133.8 ha"
        ),
        other_figures={
            "managed_crown_productive_land_base_ha": 738_249.0,
            "unavailable_ha": 538_194.5,
            "unavailable_composition": (
                "SMZA and CAR1 strategic management zones 507,249 ha, estimated "
                "reserves 26,416 ha, production-forest islands 4,530 ha "
                "(Table FMP-3 note, Tables PDF p.7)"
            ),
            "protection_forest_ha": 3_920.3,
            "total_production_forest_ha": 734_328.3,
            "total_productive_forest_ha": 738_248.6,
            "crown_total_ha_fmp1": 1_046_708.6,
            "managed_owner1_total_ha_fmp1": 957_492.0,
            "fmp1_total_ha": 1_051_779.8,
            "inventory_total_ha": 1_063_319.0,
            "inventory_total_source": (
                "Whiskey Jack 2024-2034 FMP Supplementary Documentation B - Analysis "
                "Package: 'Inventory totals 1,063,319 ha. Crown Productive forest "
                "(Owner=1 and Owner=5,7) in Table FMP-1 equals 782,338 ha'"
            ),
            "crown_productive_owner1_and_5_7_ha": 782_338.0,
            "annual_available_harvest_area_ha_per_year": 1_851.0,
            "annual_aha_trap": (
                "NOT a land base: LTMD-01 projects 1,851 ha/yr of harvest "
                "(Analysis Package, Harvest Area).  Never used as a numerator."
            ),
        },
    ),
    "MB-801": UnitSpec(
        key="MB-801",
        jurisdiction="Manitoba",
        province_code="MB",
        unit_code="801",
        unit_name="FMU 801 (Nelson River Forest Section, FML 2)",
        source_path=MANITOBA_JSON,
        where_column="MU",
        where_value=801,
        expected_epsg=26914,
        published_area_column="AREA_HA",
        published_area_is_square_metres=False,
        published_gross_ha=1_539_585.0,
        published_gross_source=(
            "manitoba_fmu_v6_features.json row MU=801, AREA_HA 1,539,585 "
            "(OpenMB, FMU v6 dated 2022-08-30)"
        ),
        chosen_ha=739_634.0,
        chosen_label="Managed (operable) Area in the FML 2 forest model",
        chosen_source=(
            "Manitoba FML 2 20-Year Forest Management Plan (2025-06-30), Part 2 "
            "Analysis and Modelling, Table 10.1, printed p.11 (PDF p.26): "
            "FMU 801 Managed Area 739,634 ha"
        ),
        other_figures={
            "unmanaged_inoperable_ha": 338_070.0,
            "model_total_area_ha": 1_077_704.0,
            "model_total_note": (
                "Table 10.1 Total Area is the productive forest landbase after net "
                "down, not the gross FMU polygon."
            ),
            "managed_definition": (
                "Part 2 s.10.1.2.1.3: 'Managed indicates the productive forest area "
                "within the model that is available for harvest (i.e., the area is "
                "operable).'"
            ),
            "nelson_river_section_gross_ha": 2_533_540.0,
            "section_gross_source": (
                "Part 2 Table 4.1 (Current Forest Description), Nelson River total "
                "area 2,533,540 ha"
            ),
        },
    ),
    "MB-67": UnitSpec(
        key="MB-67",
        jurisdiction="Manitoba",
        province_code="MB",
        unit_code="67",
        unit_name="FMU 67 (Highrock Truck Haul Zone, FML 2)",
        source_path=MANITOBA_JSON,
        where_column="MU",
        where_value=67,
        expected_epsg=26914,
        published_area_column="AREA_HA",
        published_area_is_square_metres=False,
        published_gross_ha=1_585_348.0,
        published_gross_source=(
            "manitoba_fmu_v6_features.json row MU=67, AREA_HA 1,585,348 "
            "(OpenMB, FMU v6 dated 2022-08-30)"
        ),
        chosen_ha=484_167.0,
        chosen_label="Managed (operable) Area in the FML 2 forest model",
        chosen_source=(
            "Manitoba FML 2 20-Year Forest Management Plan (2025-06-30), Part 2 "
            "Analysis and Modelling, Table 10.1, printed p.11 (PDF p.26): "
            "FMU 67 Managed Area 484,167 ha"
        ),
        other_figures={
            "unmanaged_inoperable_ha": 284_990.0,
            "model_total_area_ha": 769_157.0,
            "highrock_section_gross_ha": 3_671_895.0,
            "section_gross_source": (
                "Part 2 Table 4.1 (Current Forest Description), Highrock total area "
                "3,671,895 ha"
            ),
            "fmu_67_history": (
                "Part 1 s.6.1.2: 'FMUs 61, 62, portions of 63, 64 and 65 were "
                "combined into the new FMU 67.'"
            ),
        },
    ),
}


# ---------------------------------------------------------------------------
# Unit boundary.
# ---------------------------------------------------------------------------


def load_unit_polygon(spec: UnitSpec) -> tuple[Any, dict[str, Any]]:
    """The unit's dissolved polygon in EPSG:3978 (the geometry CRS) and its facts.

    Tile selection and subcell comparison happen in EPSG:3978; the pixel-centre
    burn happens in the raster WKT.  Returning 3978 here keeps the two steps
    separate and makes the wrong-CRS mistake impossible to make silently.
    """
    if not spec.source_path.is_file():
        raise UnitMeasurementError(f"missing unit boundary source: {spec.source_path}")
    frame = gpd.read_file(spec.source_path)
    if frame.crs is None or frame.crs.to_epsg() != spec.expected_epsg:
        raise UnitMeasurementError(
            f"{spec.source_path}: expected EPSG:{spec.expected_epsg}, got {frame.crs}"
        )
    rows = frame[frame[spec.where_column].astype(str) == str(spec.where_value)]
    if rows.empty:
        raise UnitMeasurementError(
            f"{spec.source_path}: no row with {spec.where_column}="
            f"{spec.where_value!r}"
        )

    dissolved = proven.repair_geometry(shapely.make_valid(rows.geometry.union_all()))
    if dissolved.is_empty or dissolved.area <= 0.0:
        raise UnitMeasurementError(f"{spec.key}: dissolved unit geometry is empty")

    # The layer's own area attribute is the footprint the published figures were
    # prepared against.  Reading it (rather than trusting the citation alone)
    # means a silently changed layer fails here instead of quietly moving the
    # denominator's footprint.
    published = rows[spec.published_area_column].astype(float)
    if published.isna().any():
        raise UnitMeasurementError(
            f"{spec.key}: null {spec.published_area_column} in the source rows"
        )
    published_ha = float(
        published.sum() / (10_000.0 if spec.published_area_is_square_metres else 1.0)
    )
    if not math.isclose(published_ha, spec.published_gross_ha, rel_tol=1e-6):
        raise UnitMeasurementError(
            f"{spec.key}: {spec.published_area_column} reads {published_ha:,.1f} ha but "
            f"the recorded published gross is {spec.published_gross_ha:,.1f} ha"
        )

    geometry_3978 = proven.reproject(dissolved, spec.expected_epsg, national.GEOMETRY_CRS)
    equal_area_ha = float(
        proven.reproject(dissolved, spec.expected_epsg, national.EQUAL_AREA_CRS).area
        / 10_000.0
    )
    facts = {
        "source_path": str(spec.source_path),
        "source_rows": len(rows),
        "native_crs": f"EPSG:{spec.expected_epsg}",
        "published_area_attribute": spec.published_area_column,
        "published_area_attribute_ha": published_ha,
        "unit_area_ha_equal_area": equal_area_ha,
        "published_vs_equal_area_rel_diff": abs(published_ha - equal_area_ha)
        / published_ha,
        "geometry_type": dissolved.geom_type,
        "part_count": int(len(dissolved.geoms) if hasattr(dissolved, "geoms") else 1),
    }
    return geometry_3978, facts


def candidate_slugs(unit_3978: Any, province_code: str) -> list[str]:
    """Built slugs of this province whose subcell rectangle can touch the unit.

    The test is a bounding-box test in EPSG:3978 against the subcell rectangle,
    which is exact enough to be a superset: the real intersection test happens
    after the subcell polygon is rebuilt.
    """
    static = national.load_static()
    min_x, min_y, max_x, max_y = unit_3978.bounds
    candidates: list[str] = []
    for slug in national.built_slugs():
        tile_id, province, subcell = slug.split("-")
        if province != province_code:
            continue
        row, col = int(subcell[1]), int(subcell[2])
        tile_min_x, tile_min_y, tile_max_x, tile_max_y = static["tile_bounds"][tile_id]
        width = (tile_max_x - tile_min_x) / national.GRID_SIZE
        height = (tile_max_y - tile_min_y) / national.GRID_SIZE
        x0 = tile_min_x + (col - 1) * width
        y0 = tile_min_y + (row - 1) * height
        if x0 > max_x or x0 + width < min_x or y0 > max_y or y0 + height < min_y:
            continue
        candidates.append(slug)
    return candidates


def unit_clip_ha(unit_3978: Any, slug: str) -> float:
    """Equal-area area of unit x committed subcell polygon, ha."""
    subcell = national.subcell_polygon_3978(slug)
    if not shapely.intersects(subcell, unit_3978):
        return 0.0
    clipped = shapely.intersection(subcell, unit_3978)
    if clipped.is_empty:
        return 0.0
    return float(
        proven.reproject(
            clipped, national.GEOMETRY_CRS, national.EQUAL_AREA_CRS
        ).area
        / 10_000.0
    )


# ---------------------------------------------------------------------------
# One tile, one unit.
# ---------------------------------------------------------------------------


def measure_tile_for_unit(slug: str, unit_tile_crs: Any) -> dict[str, Any]:
    """Measure one tile with the national envelope definition, plus the unit mask.

    Every step is the national run's step, called from the same module.  The
    unit mask is applied only where the national run applies the subcell mask,
    so a tile wholly inside the unit must reproduce the national per-tile
    envelope exactly - which `measure_unit` checks against the national JSON.
    """
    static = national.load_static()
    landcover_ds = national._dataset(national.SCANFI_LANDCOVER)
    age_ds = national._dataset(national.SCANFI_AGE)
    tile = proven.load_tile_window(slug, landcover_ds)
    rng = np.random.default_rng([RANDOM_SEED, zlib.crc32(slug.encode())])

    polygon_3978 = national.subcell_polygon_3978(slug)
    committed_area_ha = float(
        tile.summary["geometry"]["committed_subcell_geometry_area_ha"]
    )
    rebuilt_area_ha = float(polygon_3978.area / 10_000.0)
    area_tolerance_ha = max(0.01, 1e-6 * committed_area_ha)
    if not math.isclose(rebuilt_area_ha, committed_area_ha, abs_tol=area_tolerance_ha):
        raise UnitMeasurementError(
            f"{slug}: rebuilt subcell area {rebuilt_area_ha:.6f} ha != committed "
            f"{committed_area_ha:.6f} ha"
        )

    polygon_tile_crs = proven.reproject(
        polygon_3978, national.GEOMETRY_CRS, static["tile_crs_wkt"]
    )
    inside = proven.centre_in_polygon_mask(polygon_tile_crs, tile)
    committed_inside = int(tile.summary["geometry"]["rasterized_pixels_inside_polygon"])
    if int(np.count_nonzero(inside)) != committed_inside:
        raise UnitMeasurementError(
            f"{slug}: reconstructed subcell mask {int(np.count_nonzero(inside))} != "
            f"committed {committed_inside}"
        )

    landcover = landcover_ds.read(1, window=tile.window)
    age = age_ds.read(1, window=tile.window)
    if landcover.shape != (tile.height, tile.width):
        raise UnitMeasurementError(f"{slug}: landcover window shape mismatch")
    if age.shape != landcover.shape:
        raise UnitMeasurementError(f"{slug}: age and landcover windows differ")

    tile_forest = (
        np.isin(landcover, national.TREED_LANDCOVER)
        & inside
        & (landcover != national.LANDCOVER_NODATA)
        & (age != national.AGE_NODATA)
        & (age > 0)
    )
    committed_forest = int(tile.summary["counts"]["forest_fragments"])
    if int(np.count_nonzero(tile_forest)) != committed_forest:
        raise UnitMeasurementError(
            f"{slug}: reconstructed forest {int(np.count_nonzero(tile_forest))} != "
            f"committed {committed_forest}"
        )

    area_ha = national.pixel_area_ha(tile, national.EQUAL_AREA_CRS)
    centres_x, centres_y = proven.pixel_centre_grid(tile)

    cpcad_geometry, cpcad_hits = proven.cpcad_union_in_window(static["cpcad"], tile)
    cpcad_mask = proven.centre_in_polygon_mask(cpcad_geometry, tile)
    disagree, sampled = proven.sample_contains_xy_disagreement(
        cpcad_geometry, tile, cpcad_mask, rng
    )
    in_cpcad = cpcad_mask & inside

    inside_rows, inside_cols = np.nonzero(inside)
    mf_inside, mf_facts = national.mf_class_for_centres(
        tile, centres_x[inside_rows, inside_cols], centres_y[inside_rows, inside_cols]
    )
    mf_class = np.full(inside.shape, national.MF_NO_DATA, dtype=np.uint8)
    mf_class[inside_rows, inside_cols] = mf_inside
    mf_excluded = (mf_class == national.MF_PROTECTED_CLASS) | np.isin(
        mf_class, national.MF_OTHER_EXCLUSION_CLASSES
    )

    inside_unit = proven.centre_in_polygon_mask(unit_tile_crs, tile) & inside

    subcell_equal_area_ha = float(
        proven.reproject(
            polygon_3978, national.GEOMETRY_CRS, national.EQUAL_AREA_CRS
        ).area
        / 10_000.0
    )
    unit_clip = float(
        proven.reproject(
            shapely.intersection(polygon_tile_crs, unit_tile_crs),
            static["tile_crs_wkt"],
            national.EQUAL_AREA_CRS,
        ).area
        / 10_000.0
    )
    fully_inside = bool(
        unit_clip >= subcell_equal_area_ha * (1.0 - FULLY_INSIDE_TOLERANCE)
    )
    subcell_envelope_ha = _subcell_envelope_ha(
        area_ha, landcover, inside, in_cpcad, mf_excluded
    )

    if not np.any(inside_unit):
        # The unit crosses this subcell but no pixel centre falls inside it - a
        # sliver thinner than one 30 m pixel.  It contributes nothing, and the
        # record must still carry every key the aggregation reads.
        return {
            "slug": slug,
            "unit_pixels": 0,
            "unit_area_ha": 0.0,
            "treed_ha": 0.0,
            "treed_native_ha": 0.0,
            "excluded_ha": 0.0,
            "envelope_ha": 0.0,
            "subcell_envelope_ha": subcell_envelope_ha,
            "cpcad_only_ha": 0.0,
            "mf20_only_ha": 0.0,
            "mf_other_only_ha": 0.0,
            "both_ha": 0.0,
            "fully_inside": fully_inside,
            "unit_clip_ha": unit_clip,
            "subcell_area_ha_equal_area": subcell_equal_area_ha,
            "cpcad_features_in_window": int(cpcad_hits),
            "contains_xy_disagree": int(disagree),
            "contains_xy_sample": int(sampled),
            "mf_class_ha": {},
            "mf_class_treed_ha": {},
            "mf_facts": mf_facts,
        }

    treed = np.isin(landcover, national.TREED_LANDCOVER) & inside_unit
    excluded = treed & (in_cpcad | mf_excluded)
    envelope = treed & ~excluded

    cells = {
        "cpcad_only": treed & in_cpcad & ~mf_excluded,
        "mf20_only": treed & ~in_cpcad & (mf_class == national.MF_PROTECTED_CLASS),
        "mf_other_only": treed
        & ~in_cpcad
        & np.isin(mf_class, national.MF_OTHER_EXCLUSION_CLASSES),
        "both": treed & in_cpcad & mf_excluded,
    }
    partition_ha = sum(float(area_ha[mask].sum()) for mask in cells.values())
    excluded_ha = float(area_ha[excluded].sum())
    if not math.isclose(
        partition_ha,
        excluded_ha,
        rel_tol=national.PARTITION_REL_TOL,
        abs_tol=national.PARTITION_ABS_TOL_HA,
    ):
        raise UnitMeasurementError(
            f"{slug}: exclusion partition does not close: {partition_ha!r} != "
            f"{excluded_ha!r}"
        )
    treed_ha = float(area_ha[treed].sum())
    envelope_ha = float(area_ha[envelope].sum())
    if not math.isclose(
        envelope_ha + excluded_ha,
        treed_ha,
        rel_tol=1e-12,
        abs_tol=national.PARTITION_ABS_TOL_HA,
    ):
        raise UnitMeasurementError(f"{slug}: envelope + excluded != treed")

    class_ha: dict[str, float] = {}
    class_treed_ha: dict[str, float] = {}
    for value in np.unique(mf_class[inside_unit]):
        code = int(value)
        if code == national.MF_NO_DATA:
            continue
        selector = inside_unit & (mf_class == value)
        class_ha[str(code)] = float(area_ha[selector].sum())
        class_treed_ha[str(code)] = float(area_ha[selector & treed].sum())

    return {
        "slug": slug,
        "unit_pixels": int(np.count_nonzero(inside_unit)),
        "unit_area_ha": float(area_ha[inside_unit].sum()),
        "treed_ha": treed_ha,
        "treed_native_ha": float(
            np.count_nonzero(treed) * national.PIXEL_AREA_HA_NATIVE
        ),
        "excluded_ha": excluded_ha,
        "envelope_ha": envelope_ha,
        "subcell_envelope_ha": subcell_envelope_ha,
        "cpcad_only_ha": float(area_ha[cells["cpcad_only"]].sum()),
        "mf20_only_ha": float(area_ha[cells["mf20_only"]].sum()),
        "mf_other_only_ha": float(area_ha[cells["mf_other_only"]].sum()),
        "both_ha": float(area_ha[cells["both"]].sum()),
        "fully_inside": fully_inside,
        "unit_clip_ha": unit_clip,
        "subcell_area_ha_equal_area": subcell_equal_area_ha,
        "cpcad_features_in_window": int(cpcad_hits),
        "contains_xy_disagree": int(disagree),
        "contains_xy_sample": int(sampled),
        "mf_class_ha": class_ha,
        "mf_class_treed_ha": class_treed_ha,
        "mf_facts": mf_facts,
    }


def _subcell_envelope_ha(
    area_ha: np.ndarray,
    landcover: np.ndarray,
    inside: np.ndarray,
    in_cpcad: np.ndarray,
    mf_excluded: np.ndarray,
) -> float:
    """The national per-tile envelope, computed for the whole subcell.

    Used only to prove that the unit measurement reproduces the national run on
    tiles the unit covers entirely.  It is never the reported denominator.
    """
    treed = np.isin(landcover, national.TREED_LANDCOVER) & inside
    envelope = treed & ~(in_cpcad | mf_excluded)
    return float(area_ha[envelope].sum())


# ---------------------------------------------------------------------------
# Driver.
# ---------------------------------------------------------------------------

_WORKER_UNIT: dict[str, Any] = {}


def _worker(slug: str) -> tuple[str, str, dict[str, Any] | None, str | None]:
    try:
        record = measure_tile_for_unit(slug, _WORKER_UNIT["unit_tile_crs"])
    except Exception as error:  # noqa: BLE001 - recorded, then reported
        reason = f"{type(error).__name__}: {error}"
        FAILURES_DIR.mkdir(parents=True, exist_ok=True)
        (FAILURES_DIR / f"{_WORKER_UNIT['key']}-{slug}.json").write_text(
            json.dumps({"slug": slug, "reason": reason})
        )
        return slug, "failed", None, reason
    return slug, "ok", record, None


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(payload, sort_keys=True))
    temporary.replace(path)


def national_record(slug: str) -> dict[str, Any] | None:
    path = NATIONAL_RESULTS_DIR / f"{slug}.json"
    if not path.is_file():
        return None
    return json.loads(path.read_text())


def run_unit(spec: UnitSpec, workers: int, dry_run: bool) -> dict[str, Any]:
    started = time.time()
    static = national.load_static()
    unit_3978, boundary_facts = load_unit_polygon(spec)
    candidates = candidate_slugs(unit_3978, spec.province_code)
    clips = {slug: unit_clip_ha(unit_3978, slug) for slug in candidates}
    to_measure = [slug for slug in candidates if clips[slug] > 0.0]

    print(
        f"[{spec.key}] {spec.unit_name}: {len(candidates)} bbox candidates, "
        f"{len(to_measure)} intersect the unit, unit area "
        f"{boundary_facts['unit_area_ha_equal_area']:,.1f} ha",
        flush=True,
    )
    if dry_run:
        return {
            "key": spec.key,
            "boundary": boundary_facts,
            "candidates": candidates,
            "clips": clips,
        }

    unit_tile_crs = proven.reproject(
        unit_3978, national.GEOMETRY_CRS, static["tile_crs_wkt"]
    )
    _WORKER_UNIT["unit_tile_crs"] = unit_tile_crs
    _WORKER_UNIT["key"] = spec.key

    records: dict[str, dict[str, Any]] = {}
    failed: dict[str, str] = {}
    context = mp.get_context("fork")
    with ProcessPoolExecutor(max_workers=workers, mp_context=context) as pool:
        futures = {pool.submit(_worker, slug): slug for slug in to_measure}
        for future in as_completed(futures):
            slug, status, record, reason = future.result()
            if status != "ok" or record is None:
                failed[slug] = reason or "unknown"
                continue
            records[slug] = record

    if failed:
        raise UnitMeasurementError(f"{spec.key}: tiles failed: {failed}")

    # Prove the reuse: on tiles the unit covers entirely, the unit envelope must
    # equal the national per-tile envelope, and must equal the national JSON.
    fully_inside = [r for r in records.values() if r["fully_inside"]]
    unit_vs_subcell = [
        abs(r["envelope_ha"] - r["subcell_envelope_ha"])
        / max(r["subcell_envelope_ha"], 1e-12)
        for r in fully_inside
    ]
    unit_vs_national = []
    for record in fully_inside:
        national_payload = national_record(record["slug"])
        if national_payload is None:
            continue
        reference = float(national_payload["envelope_ha"])
        if reference <= 0.0:
            continue
        unit_vs_national.append(
            abs(record["envelope_ha"] - reference) / reference
        )

    totals = {
        "tiles_measured": len(records),
        "tiles_fully_inside": len(fully_inside),
        "unit_area_ha": sum(r["unit_area_ha"] for r in records.values()),
        "unit_clip_ha": sum(r["unit_clip_ha"] for r in records.values()),
        "treed_ha": sum(r["treed_ha"] for r in records.values()),
        "treed_native_ha": sum(r["treed_native_ha"] for r in records.values()),
        "excluded_ha": sum(r["excluded_ha"] for r in records.values()),
        "envelope_ha": sum(r["envelope_ha"] for r in records.values()),
        "cpcad_only_ha": sum(r["cpcad_only_ha"] for r in records.values()),
        "mf20_only_ha": sum(r["mf20_only_ha"] for r in records.values()),
        "mf_other_only_ha": sum(r["mf_other_only_ha"] for r in records.values()),
        "both_ha": sum(r["both_ha"] for r in records.values()),
        "contains_xy_disagree": sum(r["contains_xy_disagree"] for r in records.values()),
        "contains_xy_sample": sum(r["contains_xy_sample"] for r in records.values()),
    }
    class_ha: dict[str, float] = {}
    class_treed_ha: dict[str, float] = {}
    for record in records.values():
        for code, value in record["mf_class_ha"].items():
            class_ha[code] = class_ha.get(code, 0.0) + value
        for code, value in record["mf_class_treed_ha"].items():
            class_treed_ha[code] = class_treed_ha.get(code, 0.0) + value
    totals["mf_class_ha"] = class_ha
    totals["mf_class_treed_ha"] = class_treed_ha

    coverage = totals["unit_area_ha"] / boundary_facts["unit_area_ha_equal_area"]
    payload = {
        "key": spec.key,
        "jurisdiction": spec.jurisdiction,
        "unit_code": spec.unit_code,
        "unit_name": spec.unit_name,
        "boundary": boundary_facts,
        "published": {
            "gross_ha": spec.published_gross_ha,
            "gross_source": spec.published_gross_source,
            "chosen_ha": spec.chosen_ha,
            "chosen_label": spec.chosen_label,
            "chosen_source": spec.chosen_source,
            "other_figures": spec.other_figures,
        },
        "totals": totals,
        "coverage_of_unit_polygon": coverage,
        "reuse_check": {
            "tiles_fully_inside": len(fully_inside),
            "max_rel_diff_unit_vs_subcell": max(unit_vs_subcell, default=None),
            "n_compared_to_national_json": len(unit_vs_national),
            "max_rel_diff_unit_vs_national_json": max(
                unit_vs_national, default=None
            ),
        },
        "equal_area_crs": national.EQUAL_AREA_CRS,
        "geometry_crs": national.GEOMETRY_CRS,
        "wall_seconds": round(time.time() - started, 1),
        "tiles": records,
    }
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    _write_json(RESULTS_DIR / f"{spec.key}.json", payload)
    print(
        f"[{spec.key}] envelope {totals['envelope_ha']:,.1f} ha over "
        f"{totals['tiles_measured']} tiles, coverage {coverage:.4f}, "
        f"fully-inside reuse check max rel diff "
        f"{payload['reuse_check']['max_rel_diff_unit_vs_national_json']}, "
        f"{payload['wall_seconds']}s",
        flush=True,
    )
    return payload


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--unit", action="append", default=None)
    parser.add_argument("--workers", type=int, default=min(32, os.cpu_count() or 1))
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    keys = args.unit or list(UNITS)
    unknown = [key for key in keys if key not in UNITS]
    if unknown:
        raise SystemExit(f"unknown unit(s): {unknown}; known: {sorted(UNITS)}")

    os.environ.setdefault("GDAL_CACHEMAX", "256")
    for key in keys:
        run_unit(UNITS[key], args.workers, args.dry_run)
    return 0


if __name__ == "__main__":
    sys.exit(main())
