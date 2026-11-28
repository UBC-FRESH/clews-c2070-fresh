"""Quarantine the managed-basis curves in the national RSYC transform v1 artifact.

The ``managed_extended`` curves were fitted to QC BFEC managed AAC curves, a
net merchantable basis.  They are not comparable with the RSYC/VDYP total-volume
basis used by the transformed WS4 feed.  This script only labels the existing
artifact: it does not delete curves, rewrite volumes, or change the natural
curves.

The resulting ``curve_metadata.csv`` columns are:

* ``basis_mismatch`` -- true for every ``managed_extended`` curve;
* ``usable_total_volume`` -- false for managed curves, true for usable natural curves;
* ``comparable_total_volume`` -- same gate as ``usable_total_volume``;
* ``basis_mismatch_reason`` -- the diagnosis, empty for natural curves.
"""

from __future__ import annotations

import csv
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
DATA_ROOT = REPO_ROOT / "data"
ARTIFACT_DIR = DATA_ROOT / "derived/national/rsyc_transform_v1"
METADATA = ARTIFACT_DIR / "curve_metadata.csv"
SUMMARY = ARTIFACT_DIR / "summary.json"
MANIFEST = ARTIFACT_DIR / "manifest.json"
REPORT = ARTIFACT_DIR / "report.md"

EXPECTED_CURVES = 3948
EXPECTED_MANAGED = 1926
EXPECTED_NATURAL = 2022
NEW_COLUMNS = (
    "basis_mismatch",
    "usable_total_volume",
    "comparable_total_volume",
    "basis_mismatch_reason",
)
REASON = (
    "BFEC managed AAC donor is a net merchantable basis, not a total-volume "
    "basis: flat by age 45-50, alpha ~0.15 maps stand age 13 to raw age ~42, "
    "and same-age volume is 2.6-3.2x raw RSYC; excluded from total-volume use"
)


class QuarantineError(RuntimeError):
    """Raised when the artifact does not match the expected curve contract."""


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _write_json(path: Path, payload: Any) -> None:
    path.write_text(
        json.dumps(payload, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
    )


def label_metadata(path: Path = METADATA) -> dict[str, int]:
    """Append the quarantine columns without reformatting existing values."""
    with path.open("r", encoding="utf-8", newline="") as handle:
        rows = list(csv.reader(handle))
    if len(rows) < 2:
        raise QuarantineError(f"curve metadata is empty: {path}")
    header, body = rows[0], rows[1:]
    existing = set(header)
    if existing & set(NEW_COLUMNS):
        raise QuarantineError(
            "curve metadata already has quarantine columns; refusing to double-label"
        )
    try:
        style_index = header.index("transform_style")
        usable_index = header.index("usable")
    except ValueError as error:
        raise QuarantineError(f"curve metadata is missing a required column: {error}") from error
    if len(body) != EXPECTED_CURVES:
        raise QuarantineError(
            f"curve metadata has {len(body)} rows, expected {EXPECTED_CURVES}"
        )

    counts = {"managed": 0, "natural": 0, "other": 0, "usable": 0}
    labelled: list[list[str]] = [header + list(NEW_COLUMNS)]
    for row in body:
        if len(row) != len(header):
            raise QuarantineError("curve metadata row has the wrong field count")
        style = row[style_index]
        if style == "managed_extended":
            basis_mismatch = "True"
            usable_total = "False"
            reason = REASON
            counts["managed"] += 1
        elif style == "natural_5param":
            basis_mismatch = "False"
            usable_total = row[usable_index] == "True"
            reason = ""
            counts["natural"] += 1
            counts["usable"] += int(usable_total)
        else:
            raise QuarantineError(f"unexpected transform_style: {style!r}")
        labelled.append(
            row + [basis_mismatch, usable_total, usable_total, reason]
        )

    if counts["managed"] != EXPECTED_MANAGED or counts["natural"] != EXPECTED_NATURAL:
        raise QuarantineError(
            f"unexpected style counts: {counts['managed']} managed, "
            f"{counts['natural']} natural"
        )
    if counts["usable"] != EXPECTED_NATURAL:
        raise QuarantineError(
            f"only {counts['usable']} natural curves are usable; "
            "the corrected feed requires all natural curves"
        )

    temporary = path.with_suffix(".csv.tmp")
    with temporary.open("w", encoding="utf-8", newline="") as handle:
        csv.writer(handle, lineterminator="\n").writerows(labelled)
    temporary.replace(path)
    return counts


def update_summary(path: Path = SUMMARY) -> dict[str, Any]:
    summary = json.loads(path.read_text(encoding="utf-8"))
    summary["basis_quarantine"] = {
        "applied": True,
        "managed_style": "managed_extended",
        "managed_curves": EXPECTED_MANAGED,
        "natural_curves": EXPECTED_NATURAL,
        "managed_basis_mismatch": EXPECTED_MANAGED,
        "managed_usable_total_volume": 0,
        "managed_comparable_total_volume": 0,
        "reason": REASON,
        "diagnosis": {
            "cmai_age_managed_conifer": 13,
            "cmai_age_managed_deciduous": 18,
            "same_age_volume_ratio_range": [2.6, 3.2],
            "donor_flat_age_range": [45, 50],
            "alpha_approx": 0.15,
            "stand_age_13_maps_to_raw_age": 42,
        },
        "source_artifact": "national_rsyc_transform_v1",
        "natural_release": "national_rsyc_transform_natural_v1",
        "contract": (
            "basis_mismatch=true and usable_total_volume=false for every "
            "managed_extended curve; natural_5param curves remain usable"
        ),
        "labelled_utc": datetime.now(UTC).isoformat(timespec="seconds"),
    }
    _write_json(path, summary)
    return summary


def update_report(path: Path = REPORT) -> None:
    text = path.read_text(encoding="utf-8")
    marker = "## Basis quarantine for managed curves"
    if marker in text:
        return
    section = f"""## Basis quarantine for managed curves

All {EXPECTED_MANAGED:,} `managed_extended` curves are quarantined as basis
artifacts. The QC BFEC donor is a managed/AAC-like net merchantable volume, not
a VDYP/RSYC total volume. The donor plateaus by age 45-50, its alpha (~0.15)
maps stand age 13 to raw age ~42, and same-age volume is 2.6-3.2x the raw RSYC
curve. In `curve_metadata.csv`, these rows carry `basis_mismatch=true`,
`usable_total_volume=false`, and `comparable_total_volume=false`; provenance
columns are retained. All {EXPECTED_NATURAL:,} `natural_5param` curves remain
usable.

Use `usable_total_volume=true` rows for total-volume work: do not use
`managed_extended` rows as total volume even where `usable=true`. The corrected
feed is `national_rsyc_transform_natural_v1`, which rebuilds every cell with a
`natural_5param` donor and preserves V100.

"""
    replacement = text.replace("## Limitations", section + "## Limitations", 1)
    if replacement == text:
        replacement = text.rstrip() + "\n\n" + section
    path.write_text(replacement, encoding="utf-8")


def update_manifest(path: Path = MANIFEST) -> dict[str, Any]:
    manifest = json.loads(path.read_text(encoding="utf-8"))
    manifest["basis_quarantine"] = {
        "applied": True,
        "managed_curves": EXPECTED_MANAGED,
        "natural_curves": EXPECTED_NATURAL,
        "managed_basis_mismatch": EXPECTED_MANAGED,
        "managed_usable_total_volume": 0,
        "managed_comparable_total_volume": 0,
        "reason": REASON,
    }
    for name, output in manifest["outputs"].items():
        target = ARTIFACT_DIR / name
        if not target.is_file():
            raise QuarantineError(f"manifest output is missing: {target}")
        output["sha256"] = _sha256(target)
        output["bytes"] = int(target.stat().st_size)
    _write_json(path, manifest)
    return manifest


def main() -> None:
    counts = label_metadata()
    summary = update_summary()
    update_report()
    manifest = update_manifest()
    print(
        json.dumps(
            {
                "counts": counts,
                "basis_quarantine": summary["basis_quarantine"],
                "manifest_basis_quarantine": manifest["basis_quarantine"],
                "metadata_sha256": _sha256(METADATA),
            },
            indent=2,
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
