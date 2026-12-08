"""Command line for the national RSYC front-end build."""

from __future__ import annotations

import argparse
from pathlib import Path

from .build import (
    DEFAULT_BC_CHECKS,
    DEFAULT_BC_CURVES,
    DEFAULT_BC_FINAL_LAYER,
    DEFAULT_BC_MAP,
    DEFAULT_DURABLE_REPORT,
    DEFAULT_LIBRARY,
    DEFAULT_METADATA,
    DEFAULT_OUTPUT_DIR,
    DEFAULT_QC_CROSSWALK,
    DEFAULT_QC_CURVES,
    DEFAULT_QC_METRICS,
    BuildConfig,
    build_dataset,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--library", type=Path, default=DEFAULT_LIBRARY)
    parser.add_argument("--metadata", type=Path, default=DEFAULT_METADATA)
    parser.add_argument("--bc-map", type=Path, default=DEFAULT_BC_MAP)
    parser.add_argument("--bc-curves", type=Path, default=DEFAULT_BC_CURVES)
    parser.add_argument("--bc-checks", type=Path, default=DEFAULT_BC_CHECKS)
    parser.add_argument(
        "--bc-final-layer", type=Path, default=DEFAULT_BC_FINAL_LAYER
    )
    parser.add_argument("--qc-crosswalk", type=Path, default=DEFAULT_QC_CROSSWALK)
    parser.add_argument("--qc-curves", type=Path, default=DEFAULT_QC_CURVES)
    parser.add_argument("--qc-metrics", type=Path, default=DEFAULT_QC_METRICS)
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
        help="build only the first N cells (smoke runs)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    config = BuildConfig(
        library_path=args.library,
        metadata_path=args.metadata,
        bc_map_path=args.bc_map,
        bc_curves_path=args.bc_curves,
        bc_checks_path=args.bc_checks,
        bc_final_layer_path=args.bc_final_layer,
        qc_crosswalk_path=args.qc_crosswalk,
        qc_curves_path=args.qc_curves,
        qc_metrics_path=args.qc_metrics,
        output_dir=args.output_dir,
        durable_report_path=None if args.no_durable_report else args.durable_report,
        limit=args.limit,
    )
    summary = build_dataset(config)
    counts = summary["counts"]
    print(
        "counts:",
        {
            "attempted": counts["attempted"],
            "built": counts["built"],
            "reused_bc": counts["reused_bc"],
            "reused_qc": counts["reused_qc"],
            "unreachable": counts["unreachable"],
            "failed": counts["failed"],
        },
    )
    print(
        "target error (all retained):",
        summary["target_error"]["all_retained"],
    )
    print("outputs:", config.output_dir)
    if config.durable_report_path is not None:
        print("durable report:", config.durable_report_path)
    return 0
