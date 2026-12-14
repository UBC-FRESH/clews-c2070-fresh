#!/usr/bin/env python3
"""Report layers, fields, CRS, extent, feature count and land-base candidates
for the Ontario forest management unit payloads (shapefile + FGDB + REST).

A "land-base candidate" is any field whose name suggests a harvestable /
managed land base area or an allowable cut, rather than plain polygon area.
"""

import json
import re
import sys
from pathlib import Path

import pyogrio

RAW = Path(
    "/srv/shared-data/gep/jupyterhub16-projects/clews-c2070-fresh/data/raw/"
    "ontario_forest_management_units"
)
SCRATCH = Path("/tmp/opencode/provincial_fmu")

LANDBASE_PATTERN = re.compile(
    r"THLB|HARVEST|LAND_?BASE|LANDBASE|AREA_?HA|AAC|CFLB|AFLB|ALLOW|"
    r"OPERABLE|PRODUCTIVE|MANAGED|ELIGIB|CUTTING|OPERAT",
    re.IGNORECASE,
)


def is_landbase_candidate(name: str) -> bool:
    return bool(LANDBASE_PATTERN.search(name))


def describe_vector(path: Path) -> None:
    print(f"\n{'=' * 78}\n{path.name}\n{'=' * 78}")
    layers = pyogrio.list_layers(path)
    print(f"layers: {layers}")
    for layer_name, layer_type in layers:
        info = pyogrio.read_info(path, layer=layer_name)
        print(f"\n-- layer {layer_name!r} ({layer_type}) --")
        print(f"  features : {info['features']}")
        print(f"  geometry : {info['geometry_type']}")
        print(f"  crs      : {info['crs']}")
        print(f"  total_bounds : {info['total_bounds']}")
        fields = list(info["fields"])
        dtypes = list(info["dtypes"])
        print(f"  field count : {len(fields)}")
        print("  fields (name | dtype | land-base candidate?):")
        for field, dtype in zip(fields, dtypes):
            flag = "  <== CANDIDATE" if is_landbase_candidate(field) else ""
            print(f"    {field:28s} | {str(dtype):10s} |{flag}")


def describe_rest(path: Path) -> None:
    print(f"\n{'=' * 78}\nREST layer metadata: {path.name}\n{'=' * 78}")
    if not path.exists():
        print("  (payload absent)")
        return
    data = json.loads(path.read_text())
    for key in ("name", "type", "geometryType", "description", "copyrightText"):
        print(f"  {key:14s}: {data.get(key)}")
    extent = data.get("extent") or {}
    print(f"  extent sr    : {extent.get('spatialReference')}")
    print(
        "  extent bbox  : "
        f"{extent.get('xmin')}, {extent.get('ymin')}, "
        f"{extent.get('xmax')}, {extent.get('ymax')}"
    )
    print(f"  maxRecordCount: {data.get('maxRecordCount')}")
    fields = data.get("fields") or []
    print(f"  field count  : {len(fields)}")
    for field in fields:
        flag = "  <== CANDIDATE" if is_landbase_candidate(field.get("name", "")) else ""
        print(
            f"    {field.get('name'):28s} | {field.get('type'):18s} | "
            f"{field.get('alias')}{flag}"
        )


def main() -> int:
    shp = next((RAW / "shp").rglob("*.shp"), None)
    if shp is None:
        raise SystemExit("no shapefile found under data/raw/.../shp")
    describe_vector(shp)

    gdb = RAW / "fgdb" / "Non_Sensitive.gdb"
    if gdb.exists():
        describe_vector(gdb)

    describe_rest(SCRATCH / "on_layer20.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
