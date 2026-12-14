#!/usr/bin/env python3
"""Build the tile's land base from the national forest envelope logic.

The envelope is NOT a THLB and NOT harvestable area.  Per 30 m pixel, inside the
tile's committed subcell polygon:

    managed   = treed AND NOT CPCAD AND MF class not in {20, 31, 32, 33, 40, 50}
    unmanaged = the rest of treed

MF class 13 ("lands with no current Crown timber dispositions") is a FLAG, not a
gate; MF classes 11 and 12 are DIAGNOSTICS, not exclusions; MF value 0 is
background, neither nodata nor an exclusion.

Every piece of the measurement is the proven, debugged machinery, imported and
called unchanged:

* ``/tmp/opencode/tsa6_bias/measure.py`` -- the tile window, the pixel-centre
  burn (``all_touched=False``), the CPCAD union, the MF nearest-cell sampler and
  the four-corner shoelace area;
* ``/tmp/opencode/national_envelope/measure_national.py`` -- the committed
  subcell polygon, the equal-area CRS parameterisation and the national
  definition of the envelope.

The load-bearing facts this script re-asserts rather than assumes:

* the tile raster CRS is NAD83 Canada Lambert with ``latitude_of_origin = 0``,
  which is NOT EPSG:3978; every transform starts from the raster's own WKT;
* areas are the per-pixel four-corner shoelace in an equal-area CRS (EPSG:6931,
  cross-checked in ESRI:102001), never the native 0.09 ha/pixel and never the
  conformal 250,000 ha subcell rectangle;
* CPCAD is bbox-filtered before reprojection on the independent route.

The measurement is then proved against two independent artifacts: the committed
national per-tile result for this slug, and the TSA-level measurement of the
same tile.  A disagreement in either halts the build.

Read-only against every source.  Writes nothing outside /tmp/opencode.
"""

from __future__ import annotations

import json
import math
import sys
import zlib
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import rasterio

SCRATCH = Path("/tmp/opencode/tsa13-tile-envelope")
NATIONAL_DIR = Path("/tmp/opencode/national_envelope")
TSA13_BIAS_MEASUREMENT = Path("/tmp/opencode/tsa13_bias/measurement.json")

sys.path.insert(0, str(NATIONAL_DIR))
# measure_national puts the proven module's own directory on sys.path and imports
# it, so the two imports below resolve to the same module object.
import measure_national as nat  # noqa: E402  - the national definition of the envelope
import measure as proven  # noqa: E402  - the debugged machinery, imported whole

NODE_ID = "E6|BC|S22"
SLUG = "E6-BC-S22"
PIXEL_AREA_HA_NATIVE = proven.PIXEL_AREA_HA_NATIVE

#: The committed national measurement of this tile, which this build must
#: reproduce.  It is the authority for the envelope area the target is
#: allocated on.
NATIONAL_RESULT = NATIONAL_DIR / "results" / f"{SLUG}.json"
#: The committed result was written by another process, and the per-pixel
#: four-corner shoelace is evaluated on coordinates of order 1e7 m: its
#: granularity is ~1.5e-3 m2 per pixel and a one-ULP difference in a single
#: corner moves a pixel's area by ~1e-2 m2.  The committed artifact is therefore
#: reproduced to a numerical tolerance, never bit for bit, and the tolerance is
#: the national run's own: one 30 m pixel is 0.09 ha, so 1e-4 ha cannot hide a
#: misclassified pixel while absorbing that noise.
NATIONAL_ABS_TOLERANCE_HA = nat.PARTITION_ABS_TOL_HA
#: The TSA-level run measured the same tile in EPSG:3005 clipped to the TSA
#: polygon, so it can differ only by the two CRSs' area distortion and by the
#: pixels of the subcell that fall outside the TSA.
TSA_LEVEL_REL_TOLERANCE = 1e-3


class EnvelopeLandbaseError(RuntimeError):
    """Raised when the envelope land base cannot be built or does not verify."""


def require_reconstruction() -> dict[str, Any]:
    """Return the geometry-reconstruction report, refusing an unproved one."""
    path = SCRATCH / "reconstruct_report.json"
    if not path.is_file():
        raise EnvelopeLandbaseError(
            f"missing {path}; run reconstruct_into_scratch.py first"
        )
    report = json.loads(path.read_text())
    if report["node_id"] != NODE_ID:
        raise EnvelopeLandbaseError(
            f"{path} is for {report['node_id']!r}, not {NODE_ID!r}"
        )
    unproved = sorted(name for name, ok in report["proof"].items() if not ok)
    if unproved:
        raise EnvelopeLandbaseError(f"{path}: unproved reconstruction steps {unproved}")
    return report


def national_record() -> dict[str, Any]:
    """Return the committed national measurement of this tile."""
    if not NATIONAL_RESULT.is_file():
        raise EnvelopeLandbaseError(f"missing the national result: {NATIONAL_RESULT}")
    record = json.loads(NATIONAL_RESULT.read_text())
    if record.get("slug") != SLUG:
        raise EnvelopeLandbaseError(
            f"{NATIONAL_RESULT} describes {record.get('slug')!r}, not {SLUG!r}"
        )
    return record


def tsa_level_tile_record() -> dict[str, Any]:
    """Return the TSA-level run's measurement of this same tile."""
    if not TSA13_BIAS_MEASUREMENT.is_file():
        raise EnvelopeLandbaseError(f"missing {TSA13_BIAS_MEASUREMENT}")
    document = json.loads(TSA13_BIAS_MEASUREMENT.read_text())
    matches = [tile for tile in document["tiles"] if tile.get("slug") == SLUG]
    if len(matches) != 1:
        raise EnvelopeLandbaseError(
            f"{TSA13_BIAS_MEASUREMENT}: expected one tile row for {SLUG}, "
            f"found {len(matches)}"
        )
    return matches[0]


def close(a: float, b: float, tolerance: float, what: str) -> float:
    """Return a - b, refusing a difference above the tolerance."""
    difference = a - b
    if abs(difference) > tolerance:
        raise EnvelopeLandbaseError(
            f"{what}: {a!r} and {b!r} differ by {difference!r}, above {tolerance!r}"
        )
    return difference


def main() -> int:
    reconstruct = require_reconstruction()
    committed = national_record()
    tsa_level = tsa_level_tile_record()

    static = nat.load_static()
    with rasterio.open(nat.SCANFI_LANDCOVER) as landcover_ds, rasterio.open(
        nat.SCANFI_AGE
    ) as age_ds:
        tile = proven.load_tile_window(SLUG, landcover_ds)
        if (
            int(tile.window.col_off) != reconstruct["window"]["col_off"]
            or int(tile.window.row_off) != reconstruct["window"]["row_off"]
            or int(tile.window.width) != reconstruct["window"]["width"]
            or int(tile.window.height) != reconstruct["window"]["height"]
        ):
            raise EnvelopeLandbaseError(
                "the committed window and the reconstructed window differ"
            )

        polygon_3978 = nat.subcell_polygon_3978(SLUG)
        committed_area_ha = float(
            tile.summary["geometry"]["committed_subcell_geometry_area_ha"]
        )
        rebuilt_area_ha = float(polygon_3978.area / 10_000.0)
        close(
            rebuilt_area_ha,
            committed_area_ha,
            max(0.01, 1e-6 * committed_area_ha),
            "rebuilt subcell area",
        )

        polygon_tile_crs = proven.reproject(
            polygon_3978, nat.GEOMETRY_CRS, static["tile_crs_wkt"]
        )
        recomputed_window = nat.builder_window(polygon_tile_crs, landcover_ds)
        if recomputed_window != tile.window:
            raise EnvelopeLandbaseError(
                "the window the builder would compute differs from the committed one"
            )

        inside = proven.centre_in_polygon_mask(polygon_tile_crs, tile)
        committed_inside = int(
            tile.summary["geometry"]["rasterized_pixels_inside_polygon"]
        )
        inside_pixels = int(np.count_nonzero(inside))
        if inside_pixels != committed_inside:
            raise EnvelopeLandbaseError(
                f"reconstructed subcell mask {inside_pixels} != committed "
                f"{committed_inside}"
            )

        landcover = landcover_ds.read(1, window=tile.window)
        age = age_ds.read(1, window=tile.window)
        if landcover.shape != (tile.height, tile.width):
            raise EnvelopeLandbaseError("landcover window shape mismatch")
        if age.shape != landcover.shape:
            raise EnvelopeLandbaseError("age and landcover windows differ")

        treed = np.isin(landcover, nat.TREED_LANDCOVER) & inside
        tile_forest = (
            treed
            & (landcover != nat.LANDCOVER_NODATA)
            & (age != nat.AGE_NODATA)
            & (age > 0)
        )
        committed_forest = int(tile.summary["counts"]["forest_fragments"])
        tile_forest_pixels = int(np.count_nonzero(tile_forest))
        if tile_forest_pixels != committed_forest:
            raise EnvelopeLandbaseError(
                f"reconstructed forest {tile_forest_pixels} != committed "
                f"{committed_forest}"
            )

        area_ha = nat.pixel_area_ha(tile, nat.EQUAL_AREA_CRS)
        area_check_ha = nat.pixel_area_ha(tile, nat.EQUAL_AREA_CRS_CHECK)

        centres_x, centres_y = proven.pixel_centre_grid(tile)
        cpcad_geometry, cpcad_hits = proven.cpcad_union_in_window(
            static["cpcad"], tile
        )
        cpcad_mask = proven.centre_in_polygon_mask(cpcad_geometry, tile)
        rng = np.random.default_rng([nat.RANDOM_SEED, zlib.crc32(SLUG.encode())])
        disagree, sampled = proven.sample_contains_xy_disagreement(
            cpcad_geometry, tile, cpcad_mask, rng
        )
        in_cpcad = cpcad_mask & inside

        inside_rows, inside_cols = np.nonzero(inside)
        mf_inside, mf_facts = nat.mf_class_for_centres(
            tile,
            centres_x[inside_rows, inside_cols],
            centres_y[inside_rows, inside_cols],
        )
        mf_class = np.full(inside.shape, nat.MF_NO_DATA, dtype=np.uint8)
        mf_class[inside_rows, inside_cols] = mf_inside
        mf_outside = inside & (mf_class == nat.MF_NO_DATA)

        # The independent CPCAD route the task requires: bbox-filter in the
        # layer's own EPSG:4326, then reproject only what touches the window.
        bbox_frame = proven.load_cpcad_in_tile_crs(
            static["tile_crs_wkt"], [tile.window_box]
        )
        bbox_geometry, bbox_hits = proven.cpcad_union_in_window(bbox_frame, tile)
        bbox_mask = proven.centre_in_polygon_mask(bbox_geometry, tile)
        cpcad_routes_agree = bool(np.array_equal(bbox_mask, cpcad_mask))

    mf_protected = mf_class == nat.MF_PROTECTED_CLASS
    mf_other = np.isin(mf_class, nat.MF_OTHER_EXCLUSION_CLASSES)
    mf_excluded = mf_protected | mf_other

    cpcad_only = treed & in_cpcad & ~mf_excluded
    mf20_only = treed & ~in_cpcad & mf_protected
    mf_other_only = treed & ~in_cpcad & mf_other
    both = treed & in_cpcad & mf_excluded
    excluded = treed & (in_cpcad | mf_excluded)
    envelope = treed & ~excluded

    def ha(mask: np.ndarray) -> float:
        return float(area_ha[mask].sum())

    cells = {
        "cpcad_only": cpcad_only,
        "mf20_only": mf20_only,
        "mf_other_only": mf_other_only,
        "both": both,
    }
    partition_ha = sum(ha(mask) for mask in cells.values())
    excluded_ha = ha(excluded)
    if not math.isclose(
        partition_ha,
        excluded_ha,
        rel_tol=nat.PARTITION_REL_TOL,
        abs_tol=nat.PARTITION_ABS_TOL_HA,
    ):
        raise EnvelopeLandbaseError(
            f"the exclusion partition does not close: {partition_ha!r} != {excluded_ha!r}"
        )
    partition_pixels = sum(int(np.count_nonzero(mask)) for mask in cells.values())
    excluded_pixels = int(np.count_nonzero(excluded))
    if partition_pixels != excluded_pixels:
        raise EnvelopeLandbaseError("the exclusion partition does not close on pixels")

    treed_ha = ha(treed)
    envelope_ha = ha(envelope)
    inside_area_ha = ha(inside)
    if not math.isclose(
        envelope_ha + excluded_ha,
        treed_ha,
        rel_tol=1e-12,
        abs_tol=nat.PARTITION_ABS_TOL_HA,
    ):
        raise EnvelopeLandbaseError("envelope + excluded != treed")
    envelope_pixels = int(np.count_nonzero(envelope))
    if envelope_pixels + excluded_pixels != int(np.count_nonzero(treed)):
        raise EnvelopeLandbaseError("envelope + excluded pixels != treed pixels")

    # --- the model universe: the committed forest fragments ------------------
    pixels = pd.read_parquet(SCRATCH / "pixel_geometry.parquet")
    if len(pixels) != tile_forest_pixels:
        raise EnvelopeLandbaseError(
            f"pixel_geometry.parquet has {len(pixels)} rows, the forest mask has "
            f"{tile_forest_pixels}"
        )
    positions = np.flatnonzero(tile_forest)
    rows = positions // tile.width
    cols = positions % tile.width
    if not np.array_equal(pixels["pixel_row"].to_numpy(np.int64), rows):
        raise EnvelopeLandbaseError("pixel_geometry rows are not the forest mask order")
    if not np.array_equal(pixels["pixel_col"].to_numpy(np.int64), cols):
        raise EnvelopeLandbaseError("pixel_geometry cols are not the forest mask order")
    if not np.array_equal(
        pixels["fragment_id"].to_numpy(np.int64), np.arange(1, len(pixels) + 1)
    ):
        raise EnvelopeLandbaseError("fragment_id is not the row-major raster order")

    envelope_on_forest = envelope & tile_forest
    envelope_forest_pixels = int(np.count_nonzero(envelope_on_forest))
    envelope_forest_ha = ha(envelope_on_forest)

    out = pd.DataFrame(
        {
            "fragment_id": pixels["fragment_id"].to_numpy(np.int64),
            "pixel_row": pixels["pixel_row"].to_numpy(np.int32),
            "pixel_col": pixels["pixel_col"].to_numpy(np.int32),
            "pixel_area_ha": area_ha[rows, cols].astype(np.float64),
            "is_envelope": envelope_on_forest[rows, cols],
            "in_cpcad": in_cpcad[rows, cols],
            "mf_class": mf_class[rows, cols].astype(np.int16),
            "mf_excluded": mf_excluded[rows, cols],
        }
    )
    if not np.isfinite(out["pixel_area_ha"].to_numpy()).all():
        raise EnvelopeLandbaseError("non-finite per-pixel area")
    if (out["pixel_area_ha"].to_numpy() <= 0.0).any():
        raise EnvelopeLandbaseError("non-positive per-pixel area")
    out.to_parquet(SCRATCH / "envelope_landbase_masks.parquet", index=False)

    # --- proof against the national measurement, in this process -------------
    # measure_tile is the national code itself: running it here and demanding
    # bit-identical aggregates proves the per-pixel masks are the national ones,
    # without depending on the state of the committed artifact's floats.
    fresh = nat.measure_tile(SLUG)
    exact = (
        ("envelope area", envelope_ha, float(fresh["envelope_ha"])),
        ("treed area", treed_ha, float(fresh["treed_ha"])),
        ("excluded area", excluded_ha, float(fresh["excluded_ha"])),
        ("tile forest area", ha(tile_forest), float(fresh["tile_forest_ha"])),
        ("CPCAD area", ha(in_cpcad), float(fresh["cpcad_inside_ha"])),
        (
            "MF exclusion area",
            ha(mf_excluded & inside),
            float(fresh["mf_excluded_inside_ha"]),
        ),
        ("CPCAD-only area", ha(cpcad_only), float(fresh["cpcad_only_ha"])),
        ("MF class 20 only area", ha(mf20_only), float(fresh["mf20_only_ha"])),
        (
            "MF other-class only area",
            ha(mf_other_only),
            float(fresh["mf_other_only_ha"]),
        ),
        ("both-exclusions area", ha(both), float(fresh["both_ha"])),
        ("inside area", inside_area_ha, float(fresh["inside_area_ha"])),
    )
    inexact = [
        f"{name}: {mine!r} vs {theirs!r}"
        for name, mine, theirs in exact
        if mine != theirs
    ]
    if inexact:
        raise EnvelopeLandbaseError(
            "the per-pixel land base is not the national measurement:\n  "
            + "\n  ".join(inexact)
        )
    for name, mine, theirs in (
        ("treed pixels", int(np.count_nonzero(treed)), int(fresh["treed_pixels"])),
        (
            "forest pixels",
            tile_forest_pixels,
            int(fresh["tile_forest_pixels"]),
        ),
        ("inside pixels", inside_pixels, int(fresh["inside_pixels"])),
    ):
        if mine != theirs:
            raise EnvelopeLandbaseError(f"{name}: {mine} != the national {theirs}")

    # --- proof against the committed national artifact ------------------------
    # The committed result was written by a different process.  The per-pixel
    # four-corner shoelace is evaluated on coordinates of order 1e7 m, so its
    # granularity is ~1.5e-3 m2 per pixel and a one-ULP difference in a corner
    # moves a pixel's area by ~1e-2 m2.  The committed artifact is therefore
    # reproduced to a numerical tolerance, never bit for bit, while every pixel
    # count must match exactly.
    comparisons = (
        ("envelope area", envelope_ha, float(committed["envelope_ha"])),
        ("treed area", treed_ha, float(committed["treed_ha"])),
        ("excluded area", excluded_ha, float(committed["excluded_ha"])),
        ("tile forest area", ha(tile_forest), float(committed["tile_forest_ha"])),
        ("CPCAD area", ha(in_cpcad), float(committed["cpcad_inside_ha"])),
        (
            "MF exclusion area",
            ha(mf_excluded & inside),
            float(committed["mf_excluded_inside_ha"]),
        ),
        ("CPCAD-only area", ha(cpcad_only), float(committed["cpcad_only_ha"])),
        ("MF class 20 only area", ha(mf20_only), float(committed["mf20_only_ha"])),
        (
            "MF other-class only area",
            ha(mf_other_only),
            float(committed["mf_other_only_ha"]),
        ),
        ("both-exclusions area", ha(both), float(committed["both_ha"])),
        ("inside area", inside_area_ha, float(committed["inside_area_ha"])),
    )
    differences: dict[str, float] = {}
    offenders: list[str] = []
    for name, mine, theirs in comparisons:
        difference = mine - theirs
        differences[name.replace(" ", "_")] = difference
        if abs(difference) > NATIONAL_ABS_TOLERANCE_HA:
            offenders.append(f"{name}: {mine!r} vs {theirs!r} (difference {difference!r})")
    if offenders:
        raise EnvelopeLandbaseError(
            "the measurement does not reproduce the committed national result "
            f"(cpcad bbox route identical: {cpcad_routes_agree}):\n  "
            + "\n  ".join(offenders)
        )
    for name, mine, theirs in (
        ("treed pixels", int(np.count_nonzero(treed)), int(committed["treed_pixels"])),
        (
            "forest pixels",
            tile_forest_pixels,
            int(committed["tile_forest_pixels"]),
        ),
        ("inside pixels", inside_pixels, int(committed["inside_pixels"])),
    ):
        if mine != theirs:
            raise EnvelopeLandbaseError(
                f"{name}: {mine} != the committed national {theirs}"
            )

    # --- proof against the TSA-level measurement of the same tile -----------
    tsa_level_envelope = float(tsa_level["managed_ha"])
    tsa_level_gap = envelope_ha - tsa_level_envelope
    if abs(tsa_level_gap) / tsa_level_envelope > TSA_LEVEL_REL_TOLERANCE:
        raise EnvelopeLandbaseError(
            f"the tile envelope {envelope_ha!r} and the TSA-level measurement "
            f"{tsa_level_envelope!r} differ by more than {TSA_LEVEL_REL_TOLERANCE:.1%}"
        )

    subcell_equal_area_ha = float(
        proven.reproject(polygon_3978, nat.GEOMETRY_CRS, nat.EQUAL_AREA_CRS).area
        / 10_000.0
    )
    boundary_bound_ha = float(polygon_3978.length / 10_000.0 * nat.PIXEL_SIZE_M)
    if abs(inside_area_ha - subcell_equal_area_ha) > boundary_bound_ha:
        raise EnvelopeLandbaseError(
            "pixel areas inside the subcell differ from the subcell polygon area by "
            "more than the one-pixel boundary bound"
        )
    window_area = float(area_ha.sum())
    window_area_check = float(area_check_ha.sum())
    window_polygon_ha = float(
        proven.reproject(tile.window_box, static["tile_crs_wkt"], nat.EQUAL_AREA_CRS).area
        / 10_000.0
    )
    if not math.isclose(window_area, window_polygon_ha, rel_tol=2e-4, abs_tol=1.0):
        raise EnvelopeLandbaseError(
            "pixel areas do not sum to the window polygon area"
        )

    class_ha: dict[str, float] = {}
    class_treed_ha: dict[str, float] = {}
    for value in np.unique(mf_class[inside]):
        code = int(value)
        if code == nat.MF_NO_DATA:
            continue
        selector = inside & (mf_class == value)
        class_ha[str(code)] = ha(selector)
        class_treed_ha[str(code)] = ha(selector & treed)

    report = {
        "node_id": NODE_ID,
        "slug": SLUG,
        "land_base": {
            "definition": (
                "national forest envelope: SCANFI treed pixels (landcover 5/6/7) "
                "inside the tile's committed subcell polygon, minus CPCAD protected "
                "and conserved areas, minus Map of Forest Management classes "
                "20/31/32/33/40/50"
            ),
            "is_thlb": False,
            "is_harvestable_area": False,
            "harvestable_area_note": (
                "the envelope is NOT a THLB and NOT harvestable area; the "
                "harvestable figure used downstream is envelope x a "
                "jurisdiction-supplied share"
            ),
            "mf_class_13": "flag, not a gate",
            "mf_classes_11_12": "diagnostics, not exclusions",
            "mf_value_0": "background, neither nodata nor an exclusion",
            "cpcad_burn": "rasterize all_touched=False, pixel centre in polygon",
            "mf_sampling": "nearest cell, no interpolation",
            "sources": nat.SOURCES,
            "equal_area_crs": nat.EQUAL_AREA_CRS,
            "equal_area_crs_check": nat.EQUAL_AREA_CRS_CHECK,
            "geometry_crs": nat.GEOMETRY_CRS,
            "raster_crs_note": (
                "the tile raster CRS is NAD83 Canada Lambert with "
                "latitude_of_origin = 0, which is not EPSG:3978; every transform "
                "starts from the raster's own WKT"
            ),
        },
        "tile": {
            "window": [
                int(tile.window.col_off),
                int(tile.window.row_off),
                int(tile.window.width),
                int(tile.window.height),
            ],
            "window_matches_builder": True,
            "window_pixels": int(tile.height * tile.width),
            "inside_pixels": inside_pixels,
            "committed_inside_pixels": committed_inside,
            "subcell_area_ha_3978": rebuilt_area_ha,
            "committed_subcell_geometry_area_ha": committed_area_ha,
            "subcell_area_ha_equal_area": subcell_equal_area_ha,
            "inside_area_ha": inside_area_ha,
            "inside_minus_subcell_ha": inside_area_ha - subcell_equal_area_ha,
            "boundary_bound_ha": boundary_bound_ha,
            "treed_pixels": int(np.count_nonzero(treed)),
            "treed_ha": treed_ha,
            "treed_native_ha": float(
                np.count_nonzero(treed) * PIXEL_AREA_HA_NATIVE
            ),
            "tile_forest_pixels": tile_forest_pixels,
            "committed_forest_fragments": committed_forest,
            "tile_forest_ha": ha(tile_forest),
            "tile_forest_native_ha": float(
                tile_forest_pixels * PIXEL_AREA_HA_NATIVE
            ),
            "treed_not_forest_pixels": int(
                np.count_nonzero(treed & ~tile_forest)
            ),
            "treed_not_forest_ha": ha(treed & ~tile_forest),
            "excluded_pixels": excluded_pixels,
            "excluded_ha": excluded_ha,
            "envelope_pixels": envelope_pixels,
            "envelope_ha": envelope_ha,
            "envelope_native_ha": float(envelope_pixels * PIXEL_AREA_HA_NATIVE),
            "envelope_share_of_treed": envelope_ha / treed_ha,
            "envelope_share_of_subcell": envelope_ha / subcell_equal_area_ha,
            "envelope_on_forest_fragments_pixels": envelope_forest_pixels,
            "envelope_on_forest_fragments_ha": envelope_forest_ha,
            "envelope_on_forest_fragments_native_ha": float(
                envelope_forest_pixels * PIXEL_AREA_HA_NATIVE
            ),
            "envelope_outside_forest_fragments_ha": envelope_ha - envelope_forest_ha,
            "fragment_universe_note": (
                "the ws4 instance's universe is the committed forest fragments "
                "(SCANFI treed with a positive age), so the model's managed side is "
                "the envelope intersected with that universe; the tile envelope "
                "itself is measured over every treed pixel"
            ),
        },
        "exclusions": {
            "cpcad_only_ha": ha(cpcad_only),
            "mf20_only_ha": ha(mf20_only),
            "mf_other_only_ha": ha(mf_other_only),
            "both_ha": ha(both),
            "partition_closes": True,
            "cpcad_inside_ha": ha(in_cpcad),
            "mf_excluded_inside_ha": ha(mf_excluded & inside),
            "cpcad_features_in_window": int(cpcad_hits),
            "contains_xy_disagree": int(disagree),
            "contains_xy_sample": int(sampled),
            "mf_facts": mf_facts,
            "mf_class_ha": class_ha,
            "mf_class_treed_ha": class_treed_ha,
            "class13_ha": class_ha.get(str(nat.MF_FLAG_CLASS), 0.0),
            "class13_treed_ha": class_treed_ha.get(str(nat.MF_FLAG_CLASS), 0.0),
            "class11_ha": class_ha.get(str(nat.MF_DIAGNOSTIC_CLASSES[0]), 0.0),
            "class12_ha": class_ha.get(str(nat.MF_DIAGNOSTIC_CLASSES[1]), 0.0),
            "mf_background_inside_ha": class_ha.get(str(nat.MF_BACKGROUND_CLASS), 0.0),
            "mf_water_inside_ha": class_ha.get(str(nat.MF_WATER_CLASS), 0.0),
            "mf_outside_raster_ha": ha(mf_outside),
            "mf_outside_raster_treed_ha": ha(mf_outside & treed),
        },
        "areas": {
            "window_area_ha_equal_area": window_area,
            "window_area_ha_check_crs": window_area_check,
            "window_area_rel_diff": abs(window_area - window_area_check) / window_area,
            "method": (
                "per-pixel four-corner shoelace in an equal-area CRS; never the "
                "native 0.09 ha/pixel and never the conformal 250,000 ha rectangle"
            ),
        },
        "cross_checks": {
            "national_measurement_in_process": {
                "what": (
                    "measure_national.measure_tile run in this process; every "
                    "aggregate must be bit-identical to the per-pixel land base "
                    "built here"
                ),
                "bit_identical": True,
                "aggregates_compared": [name for name, _, _ in exact],
            },
            "national_result_path": str(NATIONAL_RESULT),
            "national_differences_ha": differences,
            "national_abs_tolerance_ha": NATIONAL_ABS_TOLERANCE_HA,
            "national_difference_note": (
                "the committed artifact was written by another process; the "
                "per-pixel shoelace is not bit-reproducible across processes, so "
                "the areas agree to ~1e-5 ha while every pixel count is identical"
            ),
            "cpcad_bbox_route": {
                "method": (
                    "bbox-filter in EPSG:4326 before reprojection, via "
                    "tsa6_bias/measure.py:load_cpcad_in_tile_crs"
                ),
                "features_selected": int(bbox_hits),
                "features_selected_by_national_route": int(cpcad_hits),
                "masks_identical": cpcad_routes_agree,
            },
            "tsa_level_measurement": {
                "path": str(TSA13_BIAS_MEASUREMENT),
                "what": (
                    "the same tile measured by the TSA-level run, in EPSG:3005, "
                    "clipped to the TSA 13 polygon"
                ),
                "envelope_ha": tsa_level_envelope,
                "envelope_gap_ha": tsa_level_gap,
                "envelope_gap_rel": tsa_level_gap / tsa_level_envelope,
                "inside_pixels_there": int(tsa_level["inside_tsa_pixels"]),
                "inside_pixels_here": inside_pixels,
                "note": (
                    "the two differ by the pixels of the subcell that fall outside "
                    "the TSA polygon and by the two equal-area CRSs; the gap is "
                    "reported, not hidden"
                ),
            },
        },
        "masks_table": {
            "path": str(SCRATCH / "envelope_landbase_masks.parquet"),
            "rows": int(len(out)),
            "columns": list(out.columns),
        },
    }
    (SCRATCH / "envelope_landbase_report.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (EnvelopeLandbaseError, nat.MeasurementError, proven.MeasurementError) as error:
        print(f"ENVELOPE LANDBASE FAILED: {error}", file=sys.stderr)
        raise SystemExit(1)
