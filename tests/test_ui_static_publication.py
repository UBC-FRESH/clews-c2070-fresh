"""Contract tests for the static publication builder's portal asset list."""

from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/build_static_publication.py"


def _builder():
    spec = importlib.util.spec_from_file_location("build_static_publication", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_new_portal_assets_are_in_the_publication_asset_list() -> None:
    builder = _builder()
    for name in (
        "national-front-end.html",
        "national-front-end.js",
        "national-front-end.css",
        "archive.html",
        "yield-curves-panel.css",
        "portal-shell.css",
        "bc-v31-review.html",
        "bc-v35-review.html",
        "bc-v36-review.html",
        "bc-v37-review.html",
        "qc-estate-join.html",
        "tsa08-estate-join.html",
        "tsa08-estate-join.css",
        "final-bc-layer.js",
    ):
        assert name in builder.APP_FILES
    assert builder.GUARD_FILE == "publication-mode.js"
    assert "publication-mode.js" not in builder.APP_FILES


def test_national_front_end_expected_counts_are_declared() -> None:
    builder = _builder()
    assert builder.NATIONAL_FRONT_END_EXPECTED == {
        "curves": 3948,
        "provinces": 13,
        "built": 2789,
        "reused_bc": 485,
        "reused_qc": 674,
    }
    assert builder.NATIONAL_FRONT_END_INDEX.as_posix() == (
        "public/data/yield_curves/national_front_end/index.json"
    )
    assert hasattr(builder, "verify_national_front_end")
