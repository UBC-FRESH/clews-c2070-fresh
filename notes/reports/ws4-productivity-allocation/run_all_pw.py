#!/usr/bin/env python3
"""Run the productivity-weighted lane for every sampled tile, a few at a time.

Each tile is driven by ``run_tile_pw.sh``, which prepares, runs the proven
five-step lane, writes the derivation report the verdict hash-binds against, runs
the fixed verdict, replays the seed's estate model against the simulator and
renders the result.  A tile that fails at any step is recorded as that failure
and never replaced by another tile's result.

Read-only against every source.  Writes only under /tmp/opencode/pw.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

OUT_DIR = Path("/tmp/opencode/pw")
TILES_DIR = OUT_DIR / "tiles"
RUN_TILE = OUT_DIR / "run_tile_pw.sh"
SAMPLE = Path("/tmp/opencode/bc_province/sample.json")


class RunError(RuntimeError):
    """Raised when the sample cannot be run at all."""


def run_one(slug: str, run_id: str, reuse: bool) -> dict[str, Any]:
    scratch = TILES_DIR / slug
    command = ["bash", str(RUN_TILE), slug, run_id]
    if reuse:
        command.append("reuse-prepare")
    started = time.time()
    completed = subprocess.run(
        command, capture_output=True, text=True, check=False, cwd=str(OUT_DIR)
    )
    (scratch / "run_tile.stdout.txt").write_text(completed.stdout, encoding="utf-8")
    (scratch / "run_tile.stderr.txt").write_text(completed.stderr, encoding="utf-8")
    return {
        "slug": slug,
        "run_id": run_id,
        "exit_code": completed.returncode,
        "seconds": round(time.time() - started, 1),
        "tail": completed.stdout.strip().splitlines()[-1:] or [""],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--jobs", type=int, default=8)
    parser.add_argument("--reuse-prepare", action="store_true")
    parser.add_argument("--slugs", default=None)
    args = parser.parse_args()

    if args.slugs:
        slugs = args.slugs.split(",")
    else:
        sample = json.loads(SAMPLE.read_text())
        slugs = [row["slug"] for row in sample["tiles"]]

    started = time.time()
    results: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        futures = {
            pool.submit(run_one, slug, args.run_id, args.reuse_prepare): slug
            for slug in slugs
        }
        for future in as_completed(futures):
            result = future.result()
            results.append(result)
            print(
                f"{result['slug']}: exit={result['exit_code']} "
                f"({result['seconds']}s) {result['tail'][0]}",
                flush=True,
            )

    results.sort(key=lambda row: row["slug"])
    summary = {
        "run_id": args.run_id,
        "tiles": len(results),
        "ok": sum(1 for row in results if row["exit_code"] == 0),
        "failed": [row["slug"] for row in results if row["exit_code"] != 0],
        "wall_seconds": round(time.time() - started, 1),
        "results": results,
    }
    (OUT_DIR / f"lane_runs_{args.run_id}.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps({k: v for k, v in summary.items() if k != "results"}, indent=2))
    return 1 if summary["failed"] else 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except RunError as error:
        print(f"RUN FAILED: {error}", file=sys.stderr)
        raise SystemExit(1)
