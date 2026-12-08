"""Command line for the national ecodistrict composition front-end build."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .build import (
    DEFAULT_AREA_FRAME,
    DEFAULT_DURABLE_REPORT,
    DEFAULT_ECOPROVINCE_FRAME,
    DEFAULT_ECOSTRAT,
    DEFAULT_MODELS,
    DEFAULT_OUTPUT_DIR,
    DEFAULT_TILE_METADATA,
    BuildConfig,
    build_dataset,
    path_is_inside,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--area-frame", type=Path, default=DEFAULT_AREA_FRAME)
    parser.add_argument(
        "--ecoprovince-frame", type=Path, default=DEFAULT_ECOPROVINCE_FRAME
    )
    parser.add_argument("--ecostrat", type=Path, default=DEFAULT_ECOSTRAT)
    parser.add_argument("--models", type=Path, default=DEFAULT_MODELS)
    parser.add_argument("--tile-metadata", type=Path, default=DEFAULT_TILE_METADATA)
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
        "--limit",
        type=int,
        default=None,
        help=(
            "build only the first N curve identities; requires an explicit "
            "--output-dir and never writes the durable report"
        ),
    )
    parser.add_argument(
        "--jobs",
        type=int,
        default=1,
        help="worker processes for the curve search; results are identical",
    )
    parser.add_argument(
        "--allow-failures",
        action="store_true",
        help=(
            "exit 0 even when a key has no model or a retained curve fails a "
            "hard check; the artifacts and summary still record the failures"
        ),
    )
    return parser


def _config(args: argparse.Namespace, parser: argparse.ArgumentParser) -> BuildConfig:
    output_dir = args.output_dir if args.output_dir is not None else DEFAULT_OUTPUT_DIR
    if args.limit is not None:
        if args.output_dir is None:
            parser.error(
                "--limit requires an explicit --output-dir; a limited run must "
                f"never write the production directory {DEFAULT_OUTPUT_DIR}"
            )
        if path_is_inside(args.output_dir, DEFAULT_OUTPUT_DIR):
            parser.error(
                f"--limit refuses the production output directory "
                f"{DEFAULT_OUTPUT_DIR}; pass a scratch --output-dir outside it"
            )
    return BuildConfig(
        area_frame_path=args.area_frame,
        ecoprovince_frame_path=args.ecoprovince_frame,
        ecostrat_path=args.ecostrat,
        models_path=args.models,
        tile_metadata_path=args.tile_metadata,
        output_dir=output_dir,
        durable_report_path=(
            None
            if args.no_durable_report or args.limit is not None
            else args.durable_report
        ),
        limit=args.limit,
        jobs=args.jobs,
    )


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    config = _config(args, parser)
    summary = build_dataset(config)
    counts = summary["counts"]
    print("counts:", counts)
    print("models by level:", {
        level: value["attempted"]
        for level, value in summary["models"]["by_selected_level"].items()
    })
    print("target sources:", summary["target_sources"])
    print("target error (all retained):", summary["target_error"]["all_retained"])
    print("outputs:", config.output_dir)
    if config.durable_report_path is not None:
        print("durable report:", config.durable_report_path)

    verification = summary["verification"]
    if not verification["passed"]:
        for failure in verification["failures"]:
            print(
                f"ERROR: {failure['check']} failed for {failure['keys']} key(s); "
                f"examples: {failure['examples']}",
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
