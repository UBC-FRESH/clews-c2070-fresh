#!/usr/bin/env python3
"""Build the ws4 fragments table and forestmodel.xml recipe for one tiled-30m node.

Land base
---------
SCANFI treed area (land-cover classes 5/6/7) outside CPCAD protected and
conserved areas AND outside the Map of Forest Management in Canada (2020)
classes 20/31/32/33/40/50, decided per 30 m pixel by ``build_cpcad_mask.py``
and ``build_mf_mask.py``.

That is a SCREENING PROXY. It is NOT a legal harvest landbase and it is NOT a
timber harvesting landbase. It overstates harvestable land because private
land, non-tenured land and operationally unreachable land all stay on the
managed side. Nothing in this build writes the string THLB as a label.

MF class 13 ("Other / no current Crown timber dispositions") is a FLAG, not a
gate: it is recorded per fragment and reported, and it is never excluded. MF
classes 11 and 12 are tenured Crown timber dispositions and are not exclusions
either; they are reported as a diagnostic.

Because the decision is per pixel and binary, each fragment becomes exactly one
row: ``IFM = 'managed'`` outside both exclusion sets, ``IFM = 'unmanaged'``
inside either. The ``RETENTION`` encoding verified on the earlier attempt is
kept: managed rows carry ``0`` and unmanaged rows ``1.0``, because ``ws4 build``
evaluates ``RETENTION`` through the managed track's retention rule.
"""

from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ElementTree
from pathlib import Path

import numpy as np
import pandas as pd

REPO_ROOT = Path("/srv/shared-data/gep/jupyterhub16-projects/clews-c2070-fresh")
DATA_ROOT = REPO_ROOT / "data"
TILED_30M = DATA_ROOT / "derived/ws4/tiled-30m"
SCRATCH = Path("/tmp/opencode/scanfi-tile-mf")
DEFAULT_NODE_ID = "I17|MB|S31"

HORIZON = 300
YEAR = 2026
PIXEL_AREA_HA = 0.09
FORBIDDEN_LABEL = "thlb"

#: The Map of Forest Management in Canada classes excluded on top of CPCAD.
MF_EXCLUSION_CLASSES = (20, 31, 32, 33, 40, 50)
#: The class that is flagged per fragment and never excluded.
MF_FLAG_CLASS = 13
#: The tenured Crown timber disposition classes, reported as a diagnostic only.
MF_TENURED_CLASSES = (11, 12)

LANDBASE_SOURCE_TEXT = (
    "SCANFI treed area outside CPCAD protected and conserved areas and outside "
    "Map of Forest Management in Canada 2020 classes 20/31/32/33/40/50 "
    "(screening proxy; not a legal harvest landbase; overstates harvestable "
    "land because private, non-tenured and unreachable land stays managed)"
)

OVERSTATES_TEXT = (
    "yes: private land, non-tenured land and operationally unreachable land are "
    "all still inside the managed side; on this tile the managed side carries no "
    "tenured Crown timber disposition at all (MF classes 11 and 12 are absent), "
    "so the managed area is MF class 13 'no current Crown timber dispositions' "
    "plus the pixels the 250 m MF layer stamps as water"
)


class BuildError(RuntimeError):
    """Raised when a fragments/recipe invariant does not close."""


def parse_node_id(node_id: str) -> tuple[str, str, int, int, Path]:
    parts = node_id.split("|")
    if len(parts) != 3 or not parts[2].startswith("S") or len(parts[2]) != 3:
        raise BuildError(f"malformed node id {node_id!r}")
    tile_id, province, subcell = parts
    tile_dir = TILED_30M / f"{tile_id}-{province}-{subcell}" / "dataset"
    if not (tile_dir / "fragments.parquet").exists():
        raise BuildError(f"{tile_dir}: no fragments.parquet")
    return tile_id, province, int(subcell[1]), int(subcell[2]), tile_dir


def analysis_unit(tile_id: str) -> int:
    """Build-local analysis-unit id: the numeric part of the tile id.

    This is an identifier local to this recipe, not a published forest
    management unit.
    """
    digits = "".join(character for character in tile_id if character.isdigit())
    if not digits:
        raise BuildError(f"tile id {tile_id!r} carries no digits for the AU id")
    return int(digits)


def build_recipe(
    curve_ids: dict[str, int],
    curves: pd.DataFrame,
    au: int,
    node_id: str,
) -> tuple[str, int, list[str]]:
    curve_xml = ['  <curve id="unity">', '    <point x="0" y="1.0" />', "  </curve>"]
    for key, curve_id in curve_ids.items():
        points = curves[curves["curve_id"] == curve_id].sort_values("x")
        if points.empty:
            raise BuildError(f"curve {key!r} (curve_id {curve_id}) has no points")
        curve_xml.append(f'  <curve id="{key}">')
        for x, y in zip(
            points["x"].to_numpy(float), points["y"].to_numpy(float), strict=True
        ):
            curve_xml.append(f'    <point x="{float(x):g}" y="{float(y)!r}" />')
        curve_xml.append("  </curve>")

    def features(curve_key: str, ifm: str) -> list[str]:
        return [
            "    <features>",
            f'      <attribute label="feature.Area.{ifm}">',
            '        <curve idref="unity" />',
            "      </attribute>",
            f'      <attribute label="feature.Yield.{ifm}.Total">',
            f'        <curve idref="{curve_key}" />',
            "      </attribute>",
            "    </features>",
        ]

    def products(curve_key: str, ifm: str) -> list[str]:
        return [
            "    <products>",
            f'      <attribute label="product.Treated.{ifm}.CC">',
            '        <curve idref="unity" />',
            "      </attribute>",
            f'      <attribute label="product.HarvestedVolume.{ifm}.Total.CC">',
            f'        <curve idref="{curve_key}" />',
            "      </attribute>",
            "    </products>",
        ]

    def managed_track() -> list[str]:
        return [
            '    <retention factor="RETENTION">',
            '      <assign field="IFM" value="\'unmanaged\'" />',
            "    </retention>",
            '    <succession breakup="999" renew="0" />',
            "    <track>",
            '      <treatment label="CC" minage="40" maxage="1000">',
            "        <produce>",
            '          <assign field="treatment" value="\'CC\'" />',
            "        </produce>",
            "        <transition>",
            '          <assign field="ORIGIN" value="\'planted\'" />',
            '          <assign field="SILV_STATE" value="\'cc_pl\'" />',
            "        </transition>",
            "      </treatment>",
            "    </track>",
        ]

    body: list[str] = []
    select_count = 0
    for key in curve_ids:
        for ifm, origin, silv in (
            ("unmanaged", "natural", "baseline"),
            ("managed", "natural", "baseline"),
            ("unmanaged", "planted", "cc_pl"),
            ("managed", "planted", "cc_pl"),
        ):
            statement = (
                f"AU eq {au} and CURVE eq '{key}' and IFM eq '{ifm}'"
                f" and ORIGIN eq '{origin}' and SILV_STATE eq '{silv}'"
            )
            body.append(f'  <select statement="{statement}">')
            body.extend(features(key, ifm))
            if ifm == "managed":
                body.extend(managed_track())
            else:
                body.append('    <succession breakup="999" renew="0" />')
                body.append("    <track />")
            body.append("  </select>")
            select_count += 1

            if ifm == "managed":
                body.append(f'  <select statement="{statement} and treatment eq \'CC\'">')
                body.extend(products(key, ifm))
                body.append("  </select>")
                select_count += 1

    xml = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<?xml-model href="https://www.spatial.ca/ForestModel.xsd"?>',
        f'<ForestModel description="SCANFI 30-m tile {node_id} treed-outside-CPCAD-and-'
        f'MF-exclusions screening-proxy build" horizon="{HORIZON}" year="{YEAR}"'
        ' match="multi">',
        *curve_xml,
        '  <define field="AU" column="AU" />',
        '  <define field="IFM" column="IFM" />',
        '  <define field="ORIGIN" column="ORIGIN" />',
        '  <define field="SILV_STATE" column="SILV_STATE" />',
        '  <define field="CURVE" column="CURVE" />',
        '  <define field="RETENTION" column="Number(column(\'RETENTION\'))" />',
        '  <define field="treatment" />',
        '  <input block="BLOCK" area="AREA_HA" age="F_AGE" exclude="BLOCK=0" />',
        '  <output messages="messages.csv" blocks="blocks.csv" features="features.csv"'
        ' products="products.csv" treatments="treatments.csv" curves="curves.csv"'
        ' tracknames="tracknames.csv" />',
        *body,
        "</ForestModel>",
        "",
    ]
    return "\n".join(xml), select_count, ["unity", *sorted(curve_ids)]


def verify_recipe(xml_text: str, fragments: pd.DataFrame) -> dict[str, object]:
    """Parse the recipe back and check it against the fragments table."""
    if FORBIDDEN_LABEL in xml_text.lower():
        raise BuildError("the recipe contains the forbidden land-base label")

    root = ElementTree.fromstring(xml_text)
    if root.find("output") is None:
        raise BuildError("the recipe carries no <output> element")

    define_columns = {
        element.get("field"): element.get("column")
        for element in root.findall("define")
    }
    missing_define_columns = sorted(
        {
            column
            for field, column in define_columns.items()
            if column is not None
            and column not in fragments.columns
            and not column.startswith("Number(")
        }
    )
    if missing_define_columns:
        raise BuildError(f"recipe defines reference missing columns: {missing_define_columns}")

    input_element = root.find("input")
    if input_element is None:
        raise BuildError("the recipe carries no <input> element")
    input_columns = {
        role: input_element.get(role) for role in ("block", "area", "age")
    }
    missing_input = sorted(
        column for column in input_columns.values() if column not in fragments.columns
    )
    if missing_input:
        raise BuildError(f"recipe <input> references missing columns: {missing_input}")

    transition_fields = {
        assign.get("field")
        for transition in root.iter("transition")
        for assign in transition.findall("assign")
    }
    if transition_fields != {"ORIGIN", "SILV_STATE"}:
        raise BuildError(
            f"a <transition> assigns {sorted(transition_fields)}; "
            "only ORIGIN and SILV_STATE are allowed"
        )

    return {
        "defines": sorted(define_columns),
        "define_columns": define_columns,
        "input_columns": input_columns,
        "has_output_element": True,
        "transition_assigns": sorted(transition_fields),
        "select_count": len(root.findall("select")),
        "curve_count": len(root.findall("curve")),
    }


def exclusion_breakdown(
    inside_cpcad: np.ndarray, mf_class: np.ndarray
) -> dict[str, object]:
    """Return the unmanaged area broken down by which exclusion produced it.

    The four categories partition the unmanaged set exactly, so their areas sum to the
    unmanaged area; the script fails if they do not.
    """
    mf_excluded = np.isin(mf_class, MF_EXCLUSION_CLASSES)
    categories = {
        "cpcad_only": inside_cpcad & ~mf_excluded,
        "mf_class_20_only": ~inside_cpcad & (mf_class == 20),
        "mf_class_31_32_33_40_50_only": ~inside_cpcad
        & np.isin(mf_class, (31, 32, 33, 40, 50)),
        "both_cpcad_and_mf": inside_cpcad & mf_excluded,
    }
    pixels = {name: int(mask.sum()) for name, mask in categories.items()}
    areas = {name: round(count * PIXEL_AREA_HA, 6) for name, count in pixels.items()}
    if sum(pixels.values()) != int((inside_cpcad | mf_excluded).sum()):
        raise BuildError("the exclusion breakdown does not partition the unmanaged set")

    per_class = {}
    for value in sorted(int(v) for v in np.unique(mf_class)):
        selected = mf_class == value
        per_class[str(value)] = {
            "pixels": int(selected.sum()),
            "area_ha": round(int(selected.sum()) * PIXEL_AREA_HA, 6),
            "pixels_inside_cpcad": int((selected & inside_cpcad).sum()),
            "pixels_outside_cpcad": int((selected & ~inside_cpcad).sum()),
            "is_exclusion": value in MF_EXCLUSION_CLASSES,
        }
    return {"pixels": pixels, "area_ha": areas, "per_class": per_class}


def main() -> int:
    node_id = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_NODE_ID
    tile_id, _, _, _, tile_dir = parse_node_id(node_id)
    au = analysis_unit(tile_id)

    fragments = pd.read_parquet(tile_dir / "fragments.parquet")
    pixels = pd.read_parquet(SCRATCH / "pixel_geometry.parquet")
    mask = pd.read_parquet(SCRATCH / "cpcad_mask.parquet")
    mask_report = json.loads((SCRATCH / "cpcad_mask_report.json").read_text())
    mf_mask = pd.read_parquet(SCRATCH / "mf_mask.parquet")
    mf_report = json.loads((SCRATCH / "mf_mask_report.json").read_text())
    if mask_report["node_id"] != node_id:
        raise BuildError(
            f"cpcad_mask_report.json is for {mask_report['node_id']!r}, not {node_id!r}"
        )
    if mf_report["node_id"] != node_id:
        raise BuildError(
            f"mf_mask_report.json is for {mf_report['node_id']!r}, not {node_id!r}"
        )

    for name, frame in (("pixels", pixels), ("mask", mask), ("mf_mask", mf_mask)):
        if len(frame) != len(fragments):
            raise BuildError(
                f"{name} has {len(frame)} rows, fragments has {len(fragments)}"
            )
        if not np.array_equal(
            frame["fragment_id"].to_numpy(), fragments["fragment_id"].to_numpy()
        ):
            raise BuildError(f"{name} is not aligned to fragments.parquet")

    if not np.allclose(fragments["area_ha"].to_numpy(), PIXEL_AREA_HA):
        raise BuildError("fragment area is not uniformly 0.09 ha")
    aflb_ha = float(fragments["area_ha"].sum())
    if abs(aflb_ha - len(fragments) * PIXEL_AREA_HA) > 1e-6:
        raise BuildError("AFLB is not treed_pixels * 0.09 ha")

    inside_cpcad = mask["inside_cpcad"].to_numpy(bool)
    mf_class = mf_mask["mf_class"].to_numpy(np.int64)
    mf_excluded = np.isin(mf_class, MF_EXCLUSION_CLASSES)
    mf_flag = mf_class == MF_FLAG_CLASS
    is_unmanaged = inside_cpcad | mf_excluded
    is_managed = ~is_unmanaged
    if int(is_managed.sum()) == 0:
        raise BuildError("the exclusion set leaves no managed fragment at all")

    out = pd.DataFrame(
        {
            "BLOCK": fragments["block_id"].to_numpy(np.int64),
            "AREA_HA": fragments["area_ha"].to_numpy(float),
            "F_AGE": fragments["age"].to_numpy(np.int64),
            "AU": np.full(len(fragments), au, dtype=np.int64),
            "IFM": np.where(is_managed, "managed", "unmanaged"),
            "ORIGIN": "natural",
            "SILV_STATE": "baseline",
            "RETENTION": np.where(is_managed, 0.0, 1.0),
            "CURVE": pixels["curve_key"].to_numpy(),
            "MF_CLASS": mf_class.astype(np.int16),
            "MF_NO_CROWN_DISPOSITION_FLAG": mf_flag,
            "LANDBASE_SOURCE": LANDBASE_SOURCE_TEXT,
        }
    )
    if not np.isfinite(out["AREA_HA"].to_numpy()).all():
        raise BuildError("non-finite AREA_HA")
    if (out["AREA_HA"] <= 0.0).any():
        raise BuildError("non-positive AREA_HA")
    if len(out) != len(fragments):
        raise BuildError("the fragments table changed row count")
    for column in ("IFM", "ORIGIN", "SILV_STATE", "CURVE", "LANDBASE_SOURCE"):
        if out[column].astype(str).str.lower().str.contains(FORBIDDEN_LABEL).any():
            raise BuildError(f"column {column} carries the forbidden land-base label")
    if out["CURVE"].isna().any():
        raise BuildError("some fragments carry no curve key")

    SCRATCH.mkdir(parents=True, exist_ok=True)
    out.to_parquet(SCRATCH / "fragments_proxy.parquet", index=False)

    curves = pd.read_parquet(tile_dir / "curves.parquet")
    manifest = json.loads((tile_dir / "manifest.json").read_text())
    specs = manifest["metadata"]["curve_specs"]
    curve_ids = {spec["curve_key"]: spec["curve_id"] for spec in specs}

    xml_text, select_count, curve_names = build_recipe(
        curve_ids, curves, au, node_id
    )
    (SCRATCH / "forestmodel.xml").write_text(xml_text, encoding="utf-8")
    recipe = verify_recipe(xml_text, out)
    if recipe["select_count"] != select_count:
        raise BuildError("select count disagrees with the parsed recipe")

    managed_ha = float(out.loc[out["IFM"] == "managed", "AREA_HA"].sum())
    unmanaged_ha = float(out.loc[out["IFM"] == "unmanaged", "AREA_HA"].sum())
    if abs(managed_ha + unmanaged_ha - aflb_ha) > 1e-6:
        raise BuildError("managed + unmanaged area does not close on the AFLB")

    breakdown = exclusion_breakdown(inside_cpcad, mf_class)
    cpcad_only_managed_ha = float((~inside_cpcad).sum() * PIXEL_AREA_HA)
    cpcad_only_unmanaged_ha = float(inside_cpcad.sum() * PIXEL_AREA_HA)
    flag_pixels = int(mf_flag.sum())
    tenured_pixels = int(np.isin(mf_class, MF_TENURED_CLASSES).sum())

    report = {
        "land_base": {
            "definition": (
                "SCANFI treed area (land-cover classes 5/6/7) outside CPCAD protected "
                "and conserved areas and outside Map of Forest Management in Canada "
                "(2020) classes 20/31/32/33/40/50, decided per 30 m pixel"
            ),
            "sources": [
                "data/raw/scanfi/v2/SCANFI_att_nfiLandcover_2025_v2_20260119.tif band 1",
                "data/raw/cpcad/cpcad_rest_current.gpkg layer cpcad",
                "data/interim/nrcan/forest_management_canada/2020_raster/Canada_MFv2020.tif band 1",
            ],
            "grain": "30 m pixel",
            "is_screening_proxy": True,
            "is_legal_harvest_landbase": False,
            "overstates_harvestable_land": OVERSTATES_TEXT,
        },
        "tile": {
            "node_id": node_id,
            "tile_dir": str(tile_dir),
            "fragments": int(len(fragments)),
            "blocks": int(fragments["block_id"].nunique()),
            "aflb_ha": round(aflb_ha, 6),
            "analysis_unit_id": au,
            "analysis_unit_note": "build-local identifier, not a published unit",
        },
        "proxy_split": {
            "aflb_ha": round(aflb_ha, 6),
            "managed_ha": round(managed_ha, 6),
            "unmanaged_ha": round(unmanaged_ha, 6),
            "managed_share_of_aflb": round(managed_ha / aflb_ha, 12),
            "unmanaged_share_of_aflb": round(unmanaged_ha / aflb_ha, 12),
            "managed_rows": int((out["IFM"] == "managed").sum()),
            "unmanaged_rows": int((out["IFM"] == "unmanaged").sum()),
            "retention_managed_values": sorted(
                out.loc[out["IFM"] == "managed", "RETENTION"].unique().tolist()
            ),
            "retention_unmanaged_values": sorted(
                out.loc[out["IFM"] == "unmanaged", "RETENTION"].unique().tolist()
            ),
        },
        "mf_exclusion": {
            "layer": "Map of Forest Management in Canada, 2020 raster (250 m, ESRI:102001)",
            "sampling": "nearest cell per 30 m pixel; see mf_mask_report.json",
            "excluded_classes": list(MF_EXCLUSION_CLASSES),
            "applied_as": (
                "an additional exclusion on top of the CPCAD split; the unmanaged set "
                "is the union of (inside CPCAD) and (MF class in 20/31/32/33/40/50)"
            ),
            "class_13_is_a_flag_not_a_gate": True,
            "class_13_flag_column": "MF_NO_CROWN_DISPOSITION_FLAG",
            "class_13_flag_pixels": flag_pixels,
            "class_13_flag_area_ha": round(flag_pixels * PIXEL_AREA_HA, 6),
            "class_13_flag_pixels_managed": int((mf_flag & is_managed).sum()),
            "class_13_flag_pixels_unmanaged": int((mf_flag & ~is_managed).sum()),
            "tenured_crown_disposition_classes": list(MF_TENURED_CLASSES),
            "tenured_crown_disposition_pixels": tenured_pixels,
            "tenured_crown_disposition_area_ha": round(tenured_pixels * PIXEL_AREA_HA, 6),
            "per_class": breakdown["per_class"],
            "unmanaged_breakdown_pixels": breakdown["pixels"],
            "unmanaged_breakdown_area_ha": breakdown["area_ha"],
        },
        "delta_vs_cpcad_only_split": {
            "cpcad_only_managed_ha": round(cpcad_only_managed_ha, 6),
            "cpcad_only_unmanaged_ha": round(cpcad_only_unmanaged_ha, 6),
            "managed_ha_delta": round(managed_ha - cpcad_only_managed_ha, 6),
            "unmanaged_ha_delta": round(unmanaged_ha - cpcad_only_unmanaged_ha, 6),
            "managed_share_delta": round(
                managed_ha / aflb_ha - cpcad_only_managed_ha / aflb_ha, 12
            ),
        },
        "fragments_table": {
            "path": str(SCRATCH / "fragments_proxy.parquet"),
            "rows": int(len(out)),
            "columns": list(out.columns),
        },
        "recipe": {
            "path": str(SCRATCH / "forestmodel.xml"),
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
        json.dumps(report, indent=2), encoding="utf-8"
    )
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BuildError as error:
        print(f"BUILD FAILED: {error}", file=sys.stderr)
        sys.exit(1)
