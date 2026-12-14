#!/usr/bin/env python3
"""Cross-check the national run against the validated 6-TSA BC run.

/tmp/opencode/tsa6_bias/*/measurement.json was produced by the same pixel-centre
logic in EPSG:3005 and was validated against every published THLB in that run.
For the 245 tiles it covers, this script compares:

  * the window area (sum of per-pixel areas) - independent of any polygon;
  * the subcell polygon area - the rebuilt polygon, measured in another CRS;
  * the tile-model forest area and the treed area, for tiles that lie wholly
    inside the TSA, where the TSA mask cannot have removed anything.

The two runs use different equal-area CRSs (EPSG:3005 there, EPSG:6931 here), so
agreement to ~1e-9 relative is the expected result and any real disagreement is
a defect in one of the two runs.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

RESULTS_DIR = Path("/tmp/opencode/national_envelope/results")
TSA6_DIR = Path("/tmp/opencode/tsa6_bias")

COMPARISONS = (
    ("window_area_ha_3005", "window_area_ha_equal_area", False),
    ("subcell_polygon_ha_3005", "subcell_area_ha_equal_area", False),
    ("tilemodel_forest_ha_3005", "tile_forest_ha", True),
    ("treed_ha_3005", "treed_ha", True),
)


def main() -> int:
    tiles: dict[str, dict] = {}
    for path in sorted(TSA6_DIR.glob("tsa*/measurement.json")):
        payload = json.loads(path.read_text())
        for record in payload["tiles"]:
            tiles[record["slug"]] = record
    if not tiles:
        print("no tsa6 measurements found")
        return 1

    present = {
        slug: json.loads((RESULTS_DIR / f"{slug}.json").read_text())
        for slug in tiles
        if (RESULTS_DIR / f"{slug}.json").is_file()
    }
    print(f"tsa6 tiles {len(tiles)}, measured here {len(present)}")

    for reference_key, local_key, needs_fully_inside in COMPARISONS:
        relative: list[float] = []
        missing = 0
        for slug, record in tiles.items():
            if needs_fully_inside and not record["fully_inside"]:
                continue
            local = present.get(slug)
            if local is None:
                missing += 1
                continue
            reference = float(record[reference_key])
            value = float(local[local_key])
            if reference == 0.0 and value == 0.0:
                continue
            relative.append(abs(value - reference) / max(abs(reference), 1e-12))
        if not relative:
            print(f"{reference_key}: no comparable tiles")
            continue
        array = np.array(relative)
        print(
            f"{reference_key:26s} vs {local_key:26s} n={array.size:4d} "
            f"max_rel={array.max():.3e} median_rel={np.median(array):.3e} "
            f"missing={missing}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
