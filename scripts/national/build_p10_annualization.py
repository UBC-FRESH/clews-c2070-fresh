#!/usr/bin/env python3
"""Run the P10 block-frame annualization (backbone G1, ADR 0012)."""

from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from workflows.national.rsyc_block_estate.annualization_build import main

if __name__ == "__main__":
    raise SystemExit(main())
