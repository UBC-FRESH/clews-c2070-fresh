#!/usr/bin/env python3
"""Publish the run manifest that binds one lane run to the artifacts it produced.

The driver writes one exit-code file per step into the run directory. This script
turns those files into ``lane_status.json`` and records the sha256 of every input
the run consumed and every artifact it produced, so a verdict can refuse to
describe evidence the run did not create.

Two rules make the manifest trustworthy:

* a step that succeeded must have left its artifacts behind -- a missing or
  unreadable output is a publication failure, never a null hash;
* the document is written to a temporary file and moved into place, so a reader
  never observes a partially written manifest.

The publisher prints ``ALL_STEPS_OK=1`` or ``ALL_STEPS_OK=0`` on stdout. The
driver reads that line rather than trusting its own bookkeeping, so a failed
publication can never be reported as a successful lane.
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path

SCHEMA_VERSION = "ws4.lane.status.v2"
LANE_STEPS = ("build", "validate", "seed", "simulate", "report")
COMPILED_TABLES = ("curves", "features", "fragments", "products", "treatments")

# (hash key, path relative to the run directory, producing step or None when the
# snapshot is taken before any step runs and is therefore always required).
ARTIFACTS: tuple[tuple[str, str, str | None], ...] = (
    ("profile_sha256", "inputs/profile.csv", None),
    ("targets_sha256", "inputs/targets.yaml", None),
    ("forestmodel_sha256", "inputs/forestmodel.xml", None),
    ("fragments_sha256", "inputs/fragments_proxy.parquet", None),
    ("scheduler_sha256", "inputs/build_profile_schedule.py", None),
    ("compiled_manifest_sha256", "compiled/manifest.json", "build"),
    ("schedule_sha256", "seed.csv", "seed"),
    ("seed_summary_sha256", "seed.summary.json", "seed"),
    ("dataset_json_sha256", "run/dataset.json", "simulate"),
    ("simulator_schedule_sha256", "run/schedule.csv", "simulate"),
    ("product_values_sha256", "run/product_values.csv", "simulate"),
    ("account_values_sha256", "run/account_values.csv", "simulate"),
    ("report_provenance_sha256", "run/report_provenance.json", "report"),
    ("report_targets_sha256", "run/report_targets.csv", "report"),
    ("report_accounts_sha256", "run/report_accounts.csv", "report"),
    ("ending_inventory_sha256", "run/ending_inventory.csv", "report"),
)


class StatusError(RuntimeError):
    """Raised when the run manifest cannot be published."""


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_step(lane_dir: Path, step: str) -> str:
    """Return the recorded status of one step, derived from its exit-code file."""
    path = lane_dir / f"{step}.exit.txt"
    if not path.is_file():
        raise StatusError(f"{lane_dir}: no exit-code file for step {step!r}")
    token = path.read_text(encoding="utf-8").strip()
    if token == "SKIPPED":
        return "skipped"
    if not token.startswith("EXIT="):
        raise StatusError(f"{path}: unrecognised exit record {token!r}")
    code = token.removeprefix("EXIT=")
    if not code.lstrip("-").isdigit():
        raise StatusError(f"{path}: unrecognised exit record {token!r}")
    return "ok" if int(code) == 0 else "failed"


def collect_hashes(lane_dir: Path, statuses: dict[str, str]) -> dict[str, object]:
    """Hash every artifact the run is required to have produced."""
    hashes: dict[str, object] = {}
    for key, relative, step in ARTIFACTS:
        if step is not None and statuses[step] != "ok":
            hashes[key] = None
            continue
        path = lane_dir / relative
        if not path.is_file():
            raise StatusError(
                f"{path}: step {step or 'snapshot'} is recorded as producing this "
                "artifact but the file is absent"
            )
        hashes[key] = sha256(path)

    tables: dict[str, str | None] = {}
    for name in COMPILED_TABLES:
        if statuses["build"] != "ok":
            tables[name] = None
            continue
        path = lane_dir / "compiled" / f"{name}.parquet"
        if not path.is_file():
            raise StatusError(f"{path}: the build step succeeded but the table is absent")
        tables[name] = sha256(path)
    hashes["compiled_tables_sha256"] = tables
    return hashes


def main() -> int:
    if len(sys.argv) < 4:
        raise StatusError(
            "usage: publish_lane_status.py <lane-dir> <key> <run-id> "
            "[--ws4-path P] [--ws4-version V] [--ws4-source-revision R]"
        )
    lane_dir = Path(sys.argv[1]).resolve()
    key, run_id = sys.argv[2], sys.argv[3]
    options: dict[str, str | None] = {
        "--ws4-path": None,
        "--ws4-version": None,
        "--ws4-source-revision": None,
    }
    rest = sys.argv[4:]
    if len(rest) % 2:
        raise StatusError(f"unpaired option in {rest!r}")
    for name, value in zip(rest[::2], rest[1::2]):
        if name not in options:
            raise StatusError(f"unknown option {name!r}")
        options[name] = value or None

    if not lane_dir.is_dir():
        raise StatusError(f"{lane_dir}: not a run directory")
    if lane_dir.name != run_id or lane_dir.parent.name != key:
        raise StatusError(
            f"{lane_dir}: the run directory is not lanes/{key}/{run_id}"
        )

    statuses = {step: read_step(lane_dir, step) for step in LANE_STEPS}
    hashes = collect_hashes(lane_dir, statuses)
    all_ok = all(value == "ok" for value in statuses.values())
    failed_step = next(
        (step for step in LANE_STEPS if statuses[step] == "failed"), None
    )

    document = {
        "schema_version": SCHEMA_VERSION,
        "key": key,
        "run_id": run_id,
        "lane_dir": str(lane_dir),
        "statuses": statuses,
        "all_steps_ok": all_ok,
        "failed_step": failed_step,
        "first_incomplete_step": next(
            (step for step in LANE_STEPS if statuses[step] != "ok"), None
        ),
        "hashes": hashes,
        "tools": {
            "ws4_path": options["--ws4-path"],
            "ws4_version": options["--ws4-version"],
            "ws4_source_revision": options["--ws4-source-revision"],
            "scheduler_sha256": hashes["scheduler_sha256"],
        },
    }

    temporary = lane_dir / f".{SCHEMA_VERSION}.tmp"
    temporary.write_text(
        json.dumps(document, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    os.replace(temporary, lane_dir / "lane_status.json")
    print(f"ALL_STEPS_OK={1 if all_ok else 0}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except StatusError as error:
        print(f"STATUS PUBLICATION FAILED: {error}", file=sys.stderr)
        raise SystemExit(1)
