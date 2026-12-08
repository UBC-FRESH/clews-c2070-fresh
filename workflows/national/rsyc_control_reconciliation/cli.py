"""Command line for the national tile x species control reconciliation."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .build import (
    DEFAULT_AREA_FRAME,
    DEFAULT_COMPOSITION_CURVES,
    DEFAULT_CONTROL_CURVES,
    DEFAULT_DURABLE_REPORT,
    DEFAULT_OUTPUT_DIR,
    DEFAULT_OVERLAY,
    DEFAULT_PRODUCTION_LIBRARY,
    BuildConfig,
    build_dataset,
)
from .reconcile import CELL_GRAINS, DEFAULT_CELL_GRAIN


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--area-frame", type=Path, default=DEFAULT_AREA_FRAME)
    parser.add_argument("--overlay", type=Path, default=DEFAULT_OVERLAY)
    parser.add_argument(
        "--control-curves", type=Path, default=DEFAULT_CONTROL_CURVES
    )
    parser.add_argument(
        "--composition-curves", type=Path, default=DEFAULT_COMPOSITION_CURVES
    )
    parser.add_argument(
        "--production-library",
        type=Path,
        default=DEFAULT_PRODUCTION_LIBRARY,
        help="optional upstream library used only as an allocation cross-check",
    )
    parser.add_argument(
        "--no-production-library",
        action="store_true",
        help="skip the upstream allocation cross-check",
    )
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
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
        "--cell-grain",
        choices=CELL_GRAINS,
        default=DEFAULT_CELL_GRAIN,
        help="reconciliation cell grain (default %(default)s)",
    )
    parser.add_argument(
        "--allow-failures",
        action="store_true",
        help=(
            "exit 0 even when a verification check fails; the artifacts and "
            "summary still record the failure"
        ),
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    config = BuildConfig(
        area_frame_path=args.area_frame,
        overlay_path=args.overlay,
        control_curves_path=args.control_curves,
        composition_curves_path=args.composition_curves,
        production_library_path=(
            None if args.no_production_library else args.production_library
        ),
        output_dir=args.output_dir,
        durable_report_path=(
            None if args.no_durable_report else args.durable_report
        ),
        cell_grain=args.cell_grain,
    )
    summary = build_dataset(config)

    counts = summary["counts"]
    factors = summary["factors"]["distribution"]
    print("cell grain:", summary["cell_grain"])
    print("counts:", counts)
    print("area:", {
        key: summary["area"][key]
        for key in (
            "source_area_ha",
            "allocated_area_ha",
            "unallocated_area_ha",
            "conserved",
        )
    })
    print("control factor:", factors)
    print("outside backbone test range:", summary["factors"][
        "outside_backbone_test_range"
    ])
    print("outputs:", config.output_dir)
    if config.durable_report_path is not None:
        print("durable report:", config.durable_report_path)

    verification = summary["verification"]
    if not verification["passed"]:
        for check in verification["checks"]:
            if not check["passed"]:
                print(
                    f"ERROR: verification check {check['check']} failed: "
                    f"{check['detail']}",
                    file=sys.stderr,
                )
        if not args.allow_failures:
            print(
                "ERROR: build failed verification; rerun with --allow-failures to "
                "keep the exit status zero",
                file=sys.stderr,
            )
            return 1
    return 0
