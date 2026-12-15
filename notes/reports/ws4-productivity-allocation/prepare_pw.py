#!/usr/bin/env python3
"""Prepare one BC tile's scratch for the productivity-weighted lane run.

The lane inputs this run consumes are the ones the area-share run already proved:
the fragments table, the recipe, the scheduler and the two land-base reports.
They are copied, not rebuilt, and every copy is hash-checked against its source,
so the productivity-weighted lane can never consume a different model than the
one the area-share lane ran on.  Only the target changes.

Steps, each recorded with its own status:

    inputs      copy and hash-verify the proven lane inputs and reports
    target      derive the tile's productivity-weighted target and write the
                profile and the targets YAML the lane snapshots

A failed step stops the run and the remaining steps are recorded as skipped.

Read-only against every source.  Writes only under the scratch root it is given.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import sys
import time
from pathlib import Path
from typing import Any, Callable

PROVEN_TILES_DIR = Path("/tmp/opencode/bc_province/tiles")
PW_DIR = Path("/tmp/opencode/pw")

sys.path.insert(0, str(PW_DIR))

import tile_target_pw  # noqa: E402

STEPS = ("inputs", "target")

#: The proven artifacts the lane snapshots, plus the two reports the target
#: derivation reads.  Nothing else is copied.
COPIED_INPUTS = (
    "fragments_proxy.parquet",
    "forestmodel.xml",
    "build_profile_schedule.py",
    "envelope_landbase_report.json",
    "fragments_report.json",
)


class PrepareError(RuntimeError):
    """Raised when a preparation step cannot be run at all."""


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _inputs(scratch: Path, slug: str) -> dict[str, str]:
    source_root = PROVEN_TILES_DIR / slug
    if not source_root.is_dir():
        raise PrepareError(f"no proven tile scratch: {source_root}")
    prepared = source_root / "prepare_steps.json"
    if not prepared.is_file():
        raise PrepareError(f"missing {prepared}")
    record = json.loads(prepared.read_text())
    if record.get("all_steps_ok") is not True:
        raise PrepareError(f"{prepared}: the proven preparation did not complete")

    scratch.mkdir(parents=True, exist_ok=True)
    hashes: dict[str, str] = {}
    for name in COPIED_INPUTS:
        source = source_root / name
        if not source.is_file():
            raise PrepareError(f"missing the proven input: {source}")
        destination = scratch / name
        shutil.copyfile(source, destination)
        digest = sha256(source)
        if sha256(destination) != digest:
            raise PrepareError(f"{destination}: the copy does not hash to its source")
        hashes[name] = digest
    (scratch / "copied_inputs.json").write_text(
        json.dumps(
            {
                "source_root": str(source_root),
                "note": (
                    "the lane inputs are the ones the area-share run proved; only the "
                    "target differs in this run"
                ),
                "sha256": hashes,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    return hashes


def _target(scratch: Path, slug: str) -> None:
    tile_target_pw.build(scratch, slug)


RUNNERS: dict[str, Callable[[Path, str], Any]] = {
    "inputs": _inputs,
    "target": _target,
}


def main() -> int:
    if len(sys.argv) < 3:
        raise PrepareError("usage: prepare_pw.py <tiles-root> <slug> [<slug> ...]")
    root = Path(sys.argv[1])
    failures = 0
    for slug in sys.argv[2:]:
        scratch = root / slug
        scratch.mkdir(parents=True, exist_ok=True)
        record: dict[str, Any] = {
            "slug": slug,
            "scratch": str(scratch),
            "steps": {},
            "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        }
        failed = False
        for step in STEPS:
            if failed:
                record["steps"][step] = {"status": "skipped"}
                continue
            started = time.time()
            try:
                RUNNERS[step](scratch, slug)
            except Exception as error:  # noqa: BLE001 - recorded, then reported
                record["steps"][step] = {
                    "status": "failed",
                    "error": f"{type(error).__name__}: {error}",
                    "seconds": round(time.time() - started, 1),
                }
                print(f"{slug} {step}: FAILED {record['steps'][step]['error']}", file=sys.stderr)
                failed = True
                continue
            record["steps"][step] = {
                "status": "ok",
                "seconds": round(time.time() - started, 1),
            }
            print(f"{slug} {step}: ok ({record['steps'][step]['seconds']}s)", flush=True)

        record["all_steps_ok"] = not failed
        (scratch / "prepare_steps.json").write_text(
            json.dumps(record, indent=2) + "\n", encoding="utf-8"
        )
        if failed:
            failures += 1
    return 1 if failures else 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except PrepareError as error:
        print(f"PREPARE FAILED: {error}", file=sys.stderr)
        raise SystemExit(1)
