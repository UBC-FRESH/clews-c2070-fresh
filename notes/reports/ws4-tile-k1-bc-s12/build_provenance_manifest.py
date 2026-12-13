#!/usr/bin/env python3
"""Write a hash-linked provenance manifest for the committed derived artifacts.

The profile CSV cannot carry a caveat: the scheduler reads exactly
``offset,annual_m3``, so the profile writer emits two columns and nothing else.
This manifest is the replacement for the claim that every artifact carries its
own note. It enumerates every committed file, its sha256 and the redistribution
restriction that applies to it.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

FAIB_RESTRICTION = (
    "FAIB THLB is Access Only -- NOT the Open Government Licence. A "
    "licence/redistribution review is required before publishing raw OR DERIVED "
    "extracts (spatial-thlb/SOURCE_METADATA.md:41-43)."
)
HECTARESBC_RESTRICTION = (
    "No licence is recorded anywhere for the HectaresBC constraint layers; the "
    "land-base report records the catalogue's rights/license_or_use_constraints "
    "fields as empty for every layer used."
)
FSD_RESTRICTION = (
    "No licence is recorded anywhere for the NRCan FSD CSVs: no PROVENANCE.csv in "
    "data/raw/nrcan_fsd/, no metadata/source-inventory.csv row, and "
    "data/derived/national/harvest_basis/manifest.json records only a URL, a "
    "sha256 and a byte count."
)
FADM_RESTRICTION = (
    "Open Government Licence - British Columbia (metadata/source-inventory.csv:40)."
)

FILE_POLICY: dict[str, tuple[str, tuple[str, ...]]] = {
    "REPORT.md": ("report", (FAIB_RESTRICTION, HECTARESBC_RESTRICTION, FSD_RESTRICTION)),
    "forestmodel.xml": ("recipe", ()),
    "derive_targets.py": ("script", ()),
    "verdict_derived.py": ("script", ()),
    "run_lane_derived.sh": ("script", ()),
    "publish_lane_status.py": ("script", ()),
    "report_fsd_series.py": ("script", ()),
    "sum_thlb_37.py": ("script", ()),
    "list_fadm_tsas.py": ("script", ()),
    "render_lane_results.py": ("script", ()),
    "build_profile_schedule.py": ("script", ()),
    "build_provenance_manifest.py": ("script", ()),
    "derivation_report.json": ("derived report", (FAIB_RESTRICTION, FSD_RESTRICTION)),
    "bc_thlb_37_report.json": ("derived report", (FAIB_RESTRICTION,)),
    "bc_thlb_37_summary.csv": ("derived report", (FAIB_RESTRICTION,)),
    "fadm_tsa_list.json": ("derived report", (FADM_RESTRICTION,)),
    "fsd_harvest_series.json": ("derived report", (FSD_RESTRICTION,)),
    "bc_landbase_report.json": (
        "derived report",
        (FAIB_RESTRICTION, HECTARESBC_RESTRICTION),
    ),
    "bc_tile_tsa_report.json": ("derived report", (FADM_RESTRICTION,)),
    "fragments_report.json": ("derived report", (FAIB_RESTRICTION,)),
    "lane_results.md": ("derived report", (FAIB_RESTRICTION,)),
    "verdict_primary_tsa25_aac.json": ("derived report", (FAIB_RESTRICTION,)),
    "profile_primary_tsa25_aac.csv": (
        "derived input",
        (FAIB_RESTRICTION,),
    ),
    "targets_primary_tsa25_aac.yaml": ("derived input", (FAIB_RESTRICTION,)),
}


class ManifestError(RuntimeError):
    """Raised when the manifest cannot be written."""


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    if len(sys.argv) < 2:
        raise ManifestError("usage: build_provenance_manifest.py <directory>")
    root = Path(sys.argv[1]).resolve()
    if not root.is_dir():
        raise ManifestError(f"not a directory: {root}")

    manifest_name = "provenance_manifest.json"
    files = sorted(
        path for path in root.iterdir() if path.is_file() and path.name != manifest_name
    )
    if not files:
        raise ManifestError(f"{root}: no files to describe")

    unclassified = [path.name for path in files if path.name not in FILE_POLICY]
    if unclassified:
        raise ManifestError(f"{root}: no policy for {unclassified}")

    entries = []
    for path in files:
        role, restrictions = FILE_POLICY[path.name]
        entries.append(
            {
                "path": path.name,
                "role": role,
                "bytes": path.stat().st_size,
                "sha256": sha256(path),
                "redistribution_restrictions": list(restrictions),
                "publishable_without_review": not restrictions,
            }
        )

    document = {
        "schema_version": "ws4.tile-k1-bc-s12.provenance.v1",
        "node_id": "K1|BC|S12",
        "tsa_code": "25",
        "target_label": (
            "TSA 25 adjusted-AAC allocation scenario using the 2020 FAIB "
            "contributing-area share; post-2021 tenure alignment unverified."
        ),
        "why_a_manifest": (
            "the profile writer emits exactly two columns because the scheduler "
            "requires them, so the profile CSV cannot carry a caveat; this "
            "manifest carries the caveat and binds it to each file by sha256"
        ),
        "restrictions": {
            "faib": FAIB_RESTRICTION,
            "hectaresbc_constraint_layers": HECTARESBC_RESTRICTION,
            "nrcan_fsd": FSD_RESTRICTION,
            "fadm_tsa_layer": FADM_RESTRICTION,
        },
        "excluded_from_this_commit": [
            "fragments parquet",
            "pixel geometry",
            "land-base masks",
            "compiled dataset",
            "seed schedules",
            "run directories",
            "simulator outputs",
        ],
        "excluded_because": (
            "AGENTS.md:7-16 keeps downloaded GIS layers, rasters, database dumps "
            "and model outputs out of the parent repository"
        ),
        "file_count": len(entries),
        "total_bytes": sum(entry["bytes"] for entry in entries),
        "files": entries,
    }
    out = root / manifest_name
    out.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"manifest": str(out), "file_count": len(entries),
                      "total_bytes": document["total_bytes"]}, indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except ManifestError as error:
        print(f"MANIFEST FAILED: {error}", file=sys.stderr)
        raise SystemExit(1)
