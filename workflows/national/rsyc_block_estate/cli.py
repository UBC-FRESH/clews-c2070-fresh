"""Command line for the national block-frame reconciliation and estate."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .artifacts import quarantine_output_dir, write_artifacts
from .build import (
    DEFAULT_DATA_ROOT,
    DEFAULT_DURABLE_REPORT,
    DEFAULT_OUTPUT_DIR,
    BuildConfig,
    build_dataset,
)
from .reconcile import CELL_GRAINS, DEFAULT_CELL_GRAIN
from .report import render_report


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--data-root",
        type=Path,
        default=DEFAULT_DATA_ROOT,
        help=f"data root holding the published inputs (default {DEFAULT_DATA_ROOT})",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help=f"output directory (default {DEFAULT_OUTPUT_DIR})",
    )
    parser.add_argument(
        "--durable-report",
        type=Path,
        default=DEFAULT_DURABLE_REPORT,
        help="durable markdown report path",
    )
    parser.add_argument(
        "--no-durable-report",
        action="store_true",
        help="skip the durable report (smoke runs)",
    )
    parser.add_argument(
        "--primary-grain",
        choices=CELL_GRAINS,
        default=DEFAULT_CELL_GRAIN,
        help="control-cell grain used for the diagnostic volumes",
    )
    parser.add_argument(
        "--no-tile-group-fallback",
        action="store_true",
        help=(
            "keep the published composition ladder instead of substituting the "
            "tile's broader species-group curve for a key resolved above the "
            "ecodistrict level"
        ),
    )
    return parser


def _config(args: argparse.Namespace) -> BuildConfig:
    return BuildConfig(
        data_root=args.data_root,
        output_dir=(
            args.output_dir
            if args.output_dir is not None
            else Path(args.data_root) / "derived/national/rsyc_block_estate_v2"
        ),
        durable_report_path=(
            None if args.no_durable_report else args.durable_report
        ),
        primary_grain=args.primary_grain,
        tile_group_fallback=not args.no_tile_group_fallback,
    )


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    config = _config(args)
    result = build_dataset(config)
    summary = result["summary"]
    if not summary["validation"]["passed"]:
        for check in summary["validation"]["checks"]:
            if not check["passed"]:
                print(
                    f"ERROR: validation check {check['check']} failed: "
                    f"{check['detail']}",
                    file=sys.stderr,
                )
        quarantine_output_dir(config.output_dir, label="estate")
        return 1
    paths = write_artifacts(config, result, render_report)

    counts = summary["counts"]
    area = summary["area"]
    factors = summary["reconciliation"][config.primary_grain]["factors"]
    print("cells:", counts["cells"], "blocks:", counts["blocks"])
    print("area (ha):", f"{area['block_frame_cell_area_ha']:,.2f}")
    print(
        "tile fallback area (ha):",
        f"{area['tile_fallback_area_ha']:,.2f}",
        f"({area['tile_fallback_share_of_area'] * 100:.4f}%)",
    )
    print("control cells:", factors["control_cells"])
    print("factor distribution:", factors["factor_distribution"])
    print("outputs:", paths)
    return 0
