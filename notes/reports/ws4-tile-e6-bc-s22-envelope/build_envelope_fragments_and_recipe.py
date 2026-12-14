#!/usr/bin/env python3
"""Build the ws4 fragments table and recipe for the tile on the national envelope.

Land base
---------
The national forest envelope, which is NOT a THLB and NOT harvestable area:
SCANFI treed pixels inside the tile's committed subcell polygon, minus CPCAD
protected and conserved areas, minus Map of Forest Management classes
20/31/32/33/40/50.  Built by ``build_envelope_landbase.py``; this script only
consumes its per-fragment masks.

Harvestable share
-----------------
A jurisdiction-supplied input, never derived.  A managed fragment's contributing
area is ``pixel_area_ha x share``, where ``pixel_area_ha`` is the fragment's own
equal-area per-pixel area and ``share`` is one number for the whole TSA:

    share = published THLB / TSA envelope = 168,501 ha / 442,884.520698 ha

That applies ONE share uniformly across the whole TSA, so the spatial pattern of
harvestability inside the TSA is not represented.  This is a known weakness and
every artifact this script writes says so.

Recipe
------
``build_fragments_and_recipe.build_recipe`` and ``verify_recipe`` are imported
whole and called unchanged, so the recipe is the proven one: the fragments
columns match the recipe's ``<define>``/``<input>``, the ``RETENTION`` encoding
is managed 0.0 / unmanaged 1.0, a ``<transition>`` assigns ``ORIGIN`` and
``SILV_STATE`` only, and ``<output>`` is present.  The only edit is the
``description`` attribute, which would otherwise claim a FAIB THLB land base.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO_ROOT = Path("/srv/shared-data/gep/jupyterhub16-projects/clews-c2070-fresh")
DATA_ROOT = REPO_ROOT / "data"
TILED_30M = DATA_ROOT / "derived/ws4/tiled-30m"
SCRATCH = Path("/tmp/opencode/tsa13-tile-envelope")
PROVEN_TILE_DIR = Path("/tmp/opencode/tsa13-tile-bc")
NODE_ID = "E6|BC|S22"

sys.path.insert(0, str(PROVEN_TILE_DIR))
sys.path.insert(0, str(SCRATCH))
import build_fragments_and_recipe as proven  # noqa: E402  - the proven recipe builder
import harvestable_share as share_module  # noqa: E402

#: The recipe builder names the land base it was written for; this lane runs on a
#: different one, so the description is corrected and the correction is asserted.
FAIB_DESCRIPTION = "FAIB THLB + HectaresBC constraint build"
ENVELOPE_DESCRIPTION = (
    "national forest envelope + TSA 13 jurisdiction-supplied harvestable share build"
)


class BuildError(RuntimeError):
    """Raised when a fragments/recipe invariant does not close."""


def landbase_source_text(share: share_module.HarvestableShare) -> str:
    """Describe the land base from the report that actually built it."""
    return (
        "National forest envelope: SCANFI treed pixels (landcover 5/6/7) inside the "
        "tile's committed subcell polygon, minus CPCAD protected and conserved "
        "areas, minus Map of Forest Management classes 20/31/32/33/40/50; MF class "
        "13 is a flag not a gate and MF classes 11/12 are diagnostics. The envelope "
        "is NOT a THLB and NOT harvestable area. Each managed fragment's "
        f"contributing area is its equal-area per-pixel area x {share.share!r}, the "
        f"TSA {share.tsa_code} harvestable share supplied by the jurisdiction "
        f"(published THLB {share.published_thlb_ha!r} ha, {share.thlb_citation}, "
        f"over the TSA envelope {share.tsa_envelope_ha!r} ha, "
        f"{share.envelope_citation}). The share is applied uniformly across the "
        "whole TSA, so the spatial pattern of harvestability inside the TSA is not "
        "represented."
    )


def main() -> int:
    tile_id, _, _, _, tile_dir = proven.parse_node_id(NODE_ID)
    au = proven.analysis_unit(tile_id)
    share = share_module.harvestable_share()

    fragments = pd.read_parquet(tile_dir / "fragments.parquet")
    pixels = pd.read_parquet(SCRATCH / "pixel_geometry.parquet")
    masks = pd.read_parquet(SCRATCH / "envelope_landbase_masks.parquet")
    landbase = json.loads((SCRATCH / "envelope_landbase_report.json").read_text())
    if landbase["node_id"] != NODE_ID:
        raise BuildError(
            f"envelope_landbase_report.json is for {landbase['node_id']!r}, "
            f"not {NODE_ID!r}"
        )
    if landbase["land_base"]["is_thlb"] or landbase["land_base"]["is_harvestable_area"]:
        raise BuildError("the land-base report claims the envelope is a THLB")

    for name, frame in (("pixels", pixels), ("masks", masks)):
        if len(frame) != len(fragments):
            raise BuildError(
                f"{name} has {len(frame)} rows, fragments has {len(fragments)}"
            )
        if not np.array_equal(
            frame["fragment_id"].to_numpy(), fragments["fragment_id"].to_numpy()
        ):
            raise BuildError(f"{name} is not aligned to fragments.parquet")

    if not np.allclose(fragments["area_ha"].to_numpy(), proven.PIXEL_AREA_HA):
        raise BuildError("source fragment area is not uniformly 0.09 ha")

    pixel_area_ha = masks["pixel_area_ha"].to_numpy(np.float64)
    is_managed = masks["is_envelope"].to_numpy(bool)
    if int(is_managed.sum()) == 0:
        raise BuildError("the envelope leaves no managed fragment at all")
    if not np.isfinite(pixel_area_ha).all() or (pixel_area_ha <= 0.0).any():
        raise BuildError("the per-pixel equal-area column is not positive and finite")

    area_ha = np.where(is_managed, pixel_area_ha * share.share, pixel_area_ha)

    out = pd.DataFrame(
        {
            "BLOCK": fragments["block_id"].to_numpy(np.int64),
            "AREA_HA": area_ha,
            "F_AGE": fragments["age"].to_numpy(np.int64),
            "AU": np.full(len(fragments), au, dtype=np.int64),
            "IFM": np.where(is_managed, "managed", "unmanaged"),
            "ORIGIN": "natural",
            "SILV_STATE": "baseline",
            "RETENTION": np.where(is_managed, 0.0, 1.0),
            "CURVE": pixels["curve_key"].to_numpy(),
            "PIXEL_AREA_HA": pixel_area_ha,
            "HARVESTABLE_SHARE": np.full(len(fragments), share.share, dtype=np.float64),
            "LANDBASE_SOURCE": landbase_source_text(share),
        }
    )
    if not np.isfinite(out["AREA_HA"].to_numpy()).all():
        raise BuildError("non-finite AREA_HA")
    if (out["AREA_HA"] <= 0.0).any():
        raise BuildError("non-positive AREA_HA")
    if len(out) != len(fragments):
        raise BuildError("the fragments table changed row count")
    if out["CURVE"].isna().any():
        raise BuildError("some fragments carry no curve key")

    SCRATCH.mkdir(parents=True, exist_ok=True)
    out.to_parquet(SCRATCH / "fragments_proxy.parquet", index=False)

    curves = pd.read_parquet(tile_dir / "curves.parquet")
    manifest = json.loads((tile_dir / "manifest.json").read_text())
    specs = manifest["metadata"]["curve_specs"]
    curve_ids = {spec["curve_key"]: spec["curve_id"] for spec in specs}

    xml_text, select_count, curve_names = proven.build_recipe(
        curve_ids, curves, au, NODE_ID
    )
    if xml_text.count(FAIB_DESCRIPTION) != 1:
        raise BuildError(
            f"the recipe carries {xml_text.count(FAIB_DESCRIPTION)} copies of the "
            f"{FAIB_DESCRIPTION!r} label; the correction is ambiguous"
        )
    xml_text = xml_text.replace(FAIB_DESCRIPTION, ENVELOPE_DESCRIPTION)
    (SCRATCH / "forestmodel.xml").write_text(xml_text, encoding="utf-8")
    recipe = proven.verify_recipe(xml_text, out)
    if recipe["select_count"] != select_count:
        raise BuildError("select count disagrees with the parsed recipe")

    managed_contributing_ha = float(out.loc[out["IFM"] == "managed", "AREA_HA"].sum())
    unmanaged_ha = float(out.loc[out["IFM"] == "unmanaged", "AREA_HA"].sum())
    managed_footprint_ha = float(pixel_area_ha[is_managed].sum())
    physical_aflb_ha = float(pixel_area_ha.sum())

    # The model's managed contributing area must be the envelope on the fragment
    # universe times the share, or the share was not applied to what was built.
    expected = float(landbase["tile"]["envelope_on_forest_fragments_ha"]) * share.share
    if abs(managed_contributing_ha - expected) > 1e-6:
        raise BuildError(
            f"managed contributing area {managed_contributing_ha!r} is not the "
            f"envelope on the fragment universe times the share {expected!r}"
        )

    report = {
        "land_base": {
            "definition": landbase["land_base"]["definition"],
            "is_thlb": False,
            "is_harvestable_area": False,
            "harvestable_area_note": landbase["land_base"]["harvestable_area_note"],
            "equal_area_crs": landbase["land_base"]["equal_area_crs"],
            "sources": landbase["land_base"]["sources"],
        },
        "harvestable_share": {
            "is_jurisdiction_supplied_input": True,
            "is_derived_from_the_envelope": False,
            "tsa_code": share.tsa_code,
            "tsa_name": share.tsa_name,
            "published_thlb_ha": share.published_thlb_ha,
            "published_thlb_citation": share.thlb_citation,
            "tsa_envelope_ha": share.tsa_envelope_ha,
            "tsa_envelope_citation": share.envelope_citation,
            "share": share.share,
            "formula": "published THLB / TSA envelope",
            "uniformity_caveat": (
                "ONE share is applied uniformly across the whole TSA, so the spatial "
                "pattern of harvestability inside the TSA is not represented. This "
                "is a known weakness of applying a jurisdiction share to a national "
                "envelope."
            ),
        },
        "tile": {
            "node_id": NODE_ID,
            "tile_dir": str(tile_dir),
            "fragments": int(len(fragments)),
            "blocks": int(fragments["block_id"].nunique()),
            "physical_aflb_ha": physical_aflb_ha,
            "physical_aflb_native_ha": float(
                len(fragments) * proven.PIXEL_AREA_HA
            ),
            "analysis_unit_id": au,
            "analysis_unit_note": (
                "build-local identifier, not a published unit and not a TSA"
            ),
        },
        "split": {
            "physical_aflb_ha": physical_aflb_ha,
            "managed_rows": int(is_managed.sum()),
            "unmanaged_rows": int((~is_managed).sum()),
            "managed_footprint_ha": managed_footprint_ha,
            "managed_contributing_ha": managed_contributing_ha,
            "unmanaged_ha": unmanaged_ha,
            "managed_footprint_share_of_aflb": managed_footprint_ha / physical_aflb_ha,
            "managed_contributing_share_of_aflb": (
                managed_contributing_ha / physical_aflb_ha
            ),
            "unmanaged_share_of_aflb": unmanaged_ha / physical_aflb_ha,
            "fragments_table_area_ha_total": managed_contributing_ha + unmanaged_ha,
            "area_closing_note": (
                "the fragments table's AREA_HA total is below the physical AFLB "
                "because managed fragments carry pixel_area_ha x share"
            ),
            "retention_managed_values": sorted(
                out.loc[out["IFM"] == "managed", "RETENTION"].unique().tolist()
            ),
            "retention_unmanaged_values": sorted(
                out.loc[out["IFM"] == "unmanaged", "RETENTION"].unique().tolist()
            ),
        },
        "fragments_table": {
            "path": str(SCRATCH / "fragments_proxy.parquet"),
            "rows": int(len(out)),
            "columns": list(out.columns),
        },
        "recipe": {
            "path": str(SCRATCH / "forestmodel.xml"),
            "description": ENVELOPE_DESCRIPTION,
            "defines": recipe["defines"],
            "define_columns": recipe["define_columns"],
            "input_columns": recipe["input_columns"],
            "has_output_element": recipe["has_output_element"],
            "transition_assigns": recipe["transition_assigns"],
            "curves": curve_names,
            "curve_count": recipe["curve_count"],
            "select_count": recipe["select_count"],
        },
    }
    (SCRATCH / "fragments_report.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (BuildError, share_module.ShareError) as error:
        print(f"BUILD FAILED: {error}", file=sys.stderr)
        raise SystemExit(1)
