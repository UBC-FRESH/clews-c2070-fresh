#!/usr/bin/env python3
"""Validate the QC proxy-flag presentation artifact.

The artifact is a copy-only summary of the final 674-curve QC layer. This
check fails if the proxy/fixed-join UID lists do not match the source metrics,
if any UID is outside the final 674 curves, or if the two UI copies diverge.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path

ARTIFACT = Path("ui/public/qc_proxy_flags.json")
PORTAL_ARTIFACT = Path("ui_publications/national-portal-v4.21/public/qc_proxy_flags.json")
METRICS = Path("tmp/qc_yield/qc_tail_closure/metrics.csv")


def fail(message: str) -> None:
    raise SystemExit("check_qc_proxy_flags: " + message)


def load_json(path: Path) -> dict:
    if not path.is_file():
        fail(f"missing file: {path}")
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        fail(f"invalid JSON in {path}: {error}")
    if not isinstance(payload, dict):
        fail(f"top-level JSON value must be an object: {path}")
    return payload


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_curve_uids(metrics_path: Path) -> set[str]:
    if not metrics_path.is_file():
        fail(f"missing metrics CSV: {metrics_path}")
    with metrics_path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        if "uid" not in (reader.fieldnames or ()):
            fail(f"metrics CSV has no uid column: {metrics_path}")
        uids = {row["uid"] for row in reader}
    if "" in uids:
        fail("metrics CSV contains a blank uid")
    return uids


def require_uids(payload: dict, key: str, expected: int) -> list[str]:
    uids = payload.get(key)
    if not isinstance(uids, list):
        fail(f"{key} must be a list")
    if len(uids) != expected:
        fail(f"{key} has {len(uids)} UIDs, expected {expected}")
    if not all(isinstance(uid, str) and uid for uid in uids):
        fail(f"{key} contains a non-string or blank UID")
    if len(set(uids)) != expected:
        fail(f"{key} contains duplicate UIDs")
    return uids


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    repo = args.repo.resolve()

    payload = load_json(repo / ARTIFACT)
    portal = load_json(repo / PORTAL_ARTIFACT)
    curve_uids = load_curve_uids(repo / METRICS)

    if payload.get("artifact") != "qc_proxy_flags_v1":
        fail("artifact must be qc_proxy_flags_v1")
    if payload.get("n_curves") != len(curve_uids):
        fail(f"n_curves={payload.get('n_curves')} does not match {len(curve_uids)} source curves")

    proxy_uids = require_uids(payload, "proxy_uids", 61)
    fixed_uids = require_uids(payload, "fixed_join_uids", 14)
    outside = sorted(uid for uid in proxy_uids + fixed_uids if uid not in curve_uids)
    if outside:
        fail(f"UIDs outside the final {len(curve_uids)} curves: {outside}")
    if not set(fixed_uids) <= set(proxy_uids):
        fail("fixed_join_uids is not a subset of proxy_uids")
    if payload.get("proxy_flagged_valid") != len(proxy_uids):
        fail("proxy_flagged_valid does not match proxy_uids length")
    if payload.get("fixed_join_count") != len(fixed_uids):
        fail("fixed_join_count does not match fixed_join_uids length")
    if payload.get("inflection_cases") != len(proxy_uids) - len(fixed_uids):
        fail("inflection_cases does not match proxy minus fixed-join UIDs")
    expected_status = {"valid": len(curve_uids), "taper_shape_unreachable": 0}
    if payload.get("status_counts") != expected_status:
        fail(f"status_counts={payload.get('status_counts')} expected {expected_status}")
    if payload != portal:
        fail("portal copy differs from ui/public copy")
    if sha256(repo / ARTIFACT) != sha256(repo / PORTAL_ARTIFACT):
        fail("portal copy is not byte-identical to ui/public copy")

    digest = sha256(repo / ARTIFACT)
    print(
        f"OK qc_proxy_flags: {len(proxy_uids)} proxy UIDs, {len(fixed_uids)} fixed-join UIDs, "
        f"{len(set(proxy_uids + fixed_uids))} unique UIDs all in {len(curve_uids)} curves; "
        f"portal copy identical (sha256 {digest})"
    )


if __name__ == "__main__":
    main()
