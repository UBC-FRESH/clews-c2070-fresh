#!/usr/bin/env python3
"""Run the proven geometry reconstruction into this lane's scratch.

The reconstruction itself is ``/tmp/opencode/tsa13-tile-bc/reconstruct_pixels.py``,
imported whole and called unchanged: only its output directory is redirected, so
the tile's pixel geometry is re-proved against the committed parquet here rather
than copied from another lane.
"""

from __future__ import annotations

import sys
from pathlib import Path

SCRATCH = Path("/tmp/opencode/tsa13-tile-envelope")
PROVEN_TILE_DIR = Path("/tmp/opencode/tsa13-tile-bc")
NODE_ID = "E6|BC|S22"

sys.path.insert(0, str(PROVEN_TILE_DIR))
import reconstruct_pixels as proven  # noqa: E402


def main() -> int:
    SCRATCH.mkdir(parents=True, exist_ok=True)
    proven.OUT_DIR = SCRATCH
    sys.argv = [sys.argv[0], NODE_ID]
    return proven.main()


if __name__ == "__main__":
    raise SystemExit(main())
