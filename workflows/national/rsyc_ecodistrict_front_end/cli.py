"""Command line for the national ecodistrict composition front-end build."""

from __future__ import annotations

import argparse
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
        "--limit",
        type=int,
        default=None,
        help="build only the first N curve identities (smoke runs)",
    )
    parser.add_argument(
        "--jobs",
        type=int,
        default=1,
        help="worker processes for the curve search; results are identical",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    config = BuildConfig(
        area_frame_path=args.area_frame,
        ecoprovince_frame_path=args.ecoprovince_frame,
        ecostrat_path=args.ecostrat,
        models_path=args.models,
        tile_metadata_path=args.tile_metadata,
        output_dir=args.output_dir,
        durable_report_path=None if args.no_durable_report else args.durable_report,
        limit=args.limit,
        jobs=args.jobs,
    )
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
    if not summary["verification"]["every_needed_key_has_a_model"]:
        print(
            "WARNING: unresolved keys:",
            summary["models"]["unresolved_keys"][:10],
        )
    return 0
