#!/usr/bin/env python3
"""Acquire the newest Manitoba forest management unit boundary vintage.

The Open Canada record for `manitoba_forest_management_boundaries` exposes only
a fused tile cache (`capabilities = Map,TilesOnly,Tilemap`, no Query), so it
cannot deliver polygons or attributes. The authoritative Manitoba source
publishes the same boundary family as vectors; the newest FMU vintage is
Version 6 (dated 2022-08-30) on the Manitoba geoportal FeatureServer.

Payload is written as Esri JSON in the service's native CRS (EPSG:26914) so the
published geometry is preserved exactly, plus a raw service-metadata snapshot.
"""

import hashlib
import json
import sys
from pathlib import Path

import urllib.request

SERVICE = (
    "https://services.arcgis.com/mMUesHYPkXjaFGfS/arcgis/rest/services/"
    "Manitoba_FMUs_Version_6/FeatureServer"
)
LAYER = 1
DEST = Path(
    "/srv/shared-data/gep/jupyterhub16-projects/clews-c2070-fresh/data/raw/"
    "manitoba_forest_management_boundaries"
)

UA = {"User-Agent": "clews-c2070-fresh/1.0 (open-data acquisition)"}


def fetch(url: str) -> bytes:
    request = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(request, timeout=120) as response:
        return response.read()


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    DEST.mkdir(parents=True, exist_ok=True)

    targets = {
        "manitoba_fmu_v6_layer.json": f"{SERVICE}/{LAYER}?f=json",
        "manitoba_fmu_v6_features.json": (
            f"{SERVICE}/{LAYER}/query?where=1%3D1&outFields=*&returnGeometry=true"
            "&outSR=26914&f=json&orderByFields=OBJECTID"
        ),
        "manitoba_fmu_v6_service.json": f"{SERVICE}?f=json",
    }

    for filename, url in targets.items():
        payload = fetch(url)
        path = DEST / filename
        path.write_bytes(payload)
        print(f"{filename:34s} {len(payload):>10d} B  sha256={sha256(path)}")
        print(f"    url: {url}")

    features = json.loads((DEST / "manitoba_fmu_v6_features.json").read_text())
    if "error" in features:
        raise SystemExit(f"service returned an error: {features['error']}")
    print(f"\nfeature count in payload: {len(features.get('features', []))}")
    print(f"declared spatialReference: {features.get('spatialReference')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
