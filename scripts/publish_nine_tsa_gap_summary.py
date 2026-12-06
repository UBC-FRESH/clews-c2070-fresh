#!/usr/bin/env python3
"""Publish the compact 9-TSA VRI gap summary used by the review page.

The full gap artifacts stay under ``tmp/bc_all/vri_full_join/nine_tsa_gap/``.
This script copies only the headline coverage/gap numbers into a small static
JSON next to the existing coverage payload, so the page can link them without
changing the 1,647-key yield-curve payload.

Outputs
-------
``ui/public/bc_nine_tsa_gap_summary.json``
``ui_publications/national-portal-v4.21/public/bc_nine_tsa_gap_summary.json``
"""

from __future__ import annotations

import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SOURCE = REPO / "tmp/bc_all/vri_full_join/nine_tsa_gap/gap_summary.json"
UI = REPO / "ui/public/bc_nine_tsa_gap_summary.json"
PORTAL = (
    REPO
    / "ui_publications/national-portal-v4.21/public/bc_nine_tsa_gap_summary.json"
)


def require(condition: bool, message: str) -> None:
    """Fail loudly instead of publishing an incomplete summary."""

    if not condition:
        raise RuntimeError(message)


def main() -> int:
    """Write the compact summary to both publication roots."""

    summary = json.loads(SOURCE.read_text(encoding="utf-8"))
    counts = summary["counts"]
    scope = summary["scope"]
    require(scope["input_rows"] == 51_200, "gap input row count changed")
    require(abs(scope["input_area_ha"] - 455_143.2) < 0.1, "gap input area changed")
    require(
        counts["resolved_rows"] + counts["unresolved_rows"] == scope["input_rows"],
        "gap row reconciliation failed",
    )
    compact = {
        "artifact": "bc_nine_tsa_gap_summary",
        "schema_version": "1.0",
        "generated_utc": summary["generated_utc"],
        "source": "tmp/bc_all/vri_full_join/nine_tsa_gap/gap_summary.json",
        "scope": {
            "description": scope["description"],
            "tsas": scope["tsas"],
            "input_rows": scope["input_rows"],
            "input_area_ha": scope["input_area_ha"],
            "gap_keys": scope["gap_keys"],
            "gap_key_definition": scope["gap_key_definition"],
        },
        "resolved": {
            "keys": counts["resolved_keys"],
            "rows": counts["resolved_rows"],
            "area_ha": counts["resolved_area_ha"],
        },
        "unresolved": {
            "keys": counts["unresolved_keys"],
            "rows": counts["unresolved_rows"],
            "area_ha": counts["unresolved_area_ha"],
        },
        "no_source_classes": summary["no_source_classes"],
        "target_sources": counts["target_sources"],
        "checks": summary["checks"],
        "psp_scaler": summary["psp_scaler"],
        "note": (
            "Separate 9-TSA VRI-gap coverage layer; it does not change the "
            "delivered 1,647-key payload or its 598 curves. Unresolved keys are "
            "named no_rysc_source/no_rysc_target; no VDYP or donor curve is "
            "invented."
        ),
    }
    encoded = json.dumps(compact, indent=2, allow_nan=False) + "\n"
    for target in (UI, PORTAL):
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(encoded, encoding="utf-8")
        print(f"wrote {target} ({target.stat().st_size:,} bytes)")
    require(UI.read_bytes() == PORTAL.read_bytes(), "gap summaries differ")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
