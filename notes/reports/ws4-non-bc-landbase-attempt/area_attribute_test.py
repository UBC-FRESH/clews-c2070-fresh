#!/usr/bin/env python3
"""Test whether the only area attributes on the two provincial FMU layers are
plain polygon areas or something that could be a harvestable land base.

Method: compute each unit's true equal-area footprint with a per-polygon
shoelace on a Lambert azimuthal equal-area projection centred on the unit, and
compare against the attribute value. If the attribute tracks total polygon
area, it is geometry, not a land-base determination.
"""

import json
import sys
from pathlib import Path

import pyogrio
from pyproj import CRS, Transformer
from shapely.geometry import shape
from shapely.ops import transform

DATA = Path(
    "/srv/shared-data/gep/jupyterhub16-projects/clews-c2070-fresh/data/raw"
)
ON_SHP = next((DATA / "ontario_forest_management_units" / "shp").rglob("*.shp"))
ON_GDB = DATA / "ontario_forest_management_units" / "fgdb" / "Non_Sensitive.gdb"
MB_JSON = DATA / "manitoba_forest_management_boundaries" / "manitoba_fmu_v6_features.json"


def equal_area_crs(lon: float, lat: float) -> CRS:
    return CRS.from_proj4(
        f"+proj=laea +lat_0={lat} +lon_0={lon} +datum=NAD83 +units=m +no_defs"
    )


def area_ha(geom, source_crs: CRS) -> float:
    lon, lat = Transformer.from_crs(
        source_crs, CRS.from_epsg(4269), always_xy=True
    ).transform(geom.centroid.x, geom.centroid.y)
    target = equal_area_crs(lon, lat)
    projected = transform(
        Transformer.from_crs(source_crs, target, always_xy=True).transform, geom
    )
    return projected.area / 10_000.0


def report_ontario() -> None:
    print("=" * 78)
    print("ONTARIO  FOREST_MANAGEMENT_UNIT  (shapefile + FGDB)")
    print("=" * 78)
    frame = pyogrio.read_dataframe(ON_SHP)
    source_crs = CRS.from_user_input(frame.crs)
    print(f"crs: {source_crs.to_string()}   features: {len(frame)}")

    header = (
        f"{'FMU_CODE':<12}{'FMU_NAME':<30}{'SYS_AREA':>16}"
        f"{'computed_ha':>16}{'ratio':>9}"
    )
    print(header)
    print("-" * len(header))
    rows = []
    for _, row in frame.iterrows():
        computed = area_ha(row.geometry, source_crs)
        ratio = row["SYS_AREA"] / computed if computed else float("nan")
        rows.append((row["FMU_CODE"], row["FMU_NAME"], row["SYS_AREA"], computed, ratio))
    for code, name, sys_area, computed, ratio in sorted(rows, key=lambda r: r[2]):
        print(f"{str(code):<12}{str(name)[:29]:<30}{sys_area:>16.2f}{computed:>16.2f}{ratio:>9.4f}")

    print(
        "\nratio stats (SYS_AREA / equal-area polygon hectares): "
        f"min={min(r[4] for r in rows):.4f} "
        f"max={max(r[4] for r in rows):.4f} "
        f"mean={sum(r[4] for r in rows) / len(rows):.4f}"
    )

    gdb = pyogrio.read_dataframe(ON_GDB)
    print(f"\nFGDB SYSTEM_CALCULATED_AREA total : {gdb['SYSTEM_CALCULATED_AREA'].sum():,.2f}")
    print(f"shapefile SYS_AREA total          : {frame['SYS_AREA'].sum():,.2f}")


def report_manitoba() -> None:
    print("\n" + "=" * 78)
    print("MANITOBA  Manitoba FMUs - Version 6  (Esri JSON, EPSG:26914)")
    print("=" * 78)
    payload = json.loads(MB_JSON.read_text())
    source_crs = CRS.from_epsg(payload["spatialReference"]["latestWkid"])
    print(f"crs: {source_crs.to_string()}   features: {len(payload['features'])}")

    header = (
        f"{'MU':>5}{'SEC':>5}  {'SEC_NAME':<26}{'AREA_HA':>16}"
        f"{'computed_ha':>16}{'ratio':>9}"
    )
    print(header)
    print("-" * len(header))
    rows = []
    for feature in payload["features"]:
        attrs = feature["attributes"]
        geom = shape(
            {
                "type": "Polygon",
                "coordinates": feature["geometry"]["rings"],
            }
        )
        computed = area_ha(geom, source_crs)
        ratio = attrs["AREA_HA"] / computed if computed else float("nan")
        rows.append(
            (attrs["MU"], attrs["SECTION"], attrs["SEC_NAME"], attrs["AREA_HA"], computed, ratio)
        )
    for mu, sec, sec_name, area, computed, ratio in sorted(rows, key=lambda r: r[3]):
        print(
            f"{mu:>5}{sec:>5}  {str(sec_name)[:25]:<26}{area:>16.2f}"
            f"{computed:>16.2f}{ratio:>9.4f}"
        )

    print(
        "\nratio stats (AREA_HA / equal-area polygon hectares): "
        f"min={min(r[5] for r in rows):.4f} "
        f"max={max(r[5] for r in rows):.4f} "
        f"mean={sum(r[5] for r in rows) / len(rows):.4f}"
    )
    print(f"AREA_HA total        : {sum(r[3] for r in rows):,.2f} ha")
    print(f"computed area total  : {sum(r[4] for r in rows):,.2f} ha")


def main() -> int:
    report_ontario()
    report_manitoba()
    return 0


if __name__ == "__main__":
    sys.exit(main())
