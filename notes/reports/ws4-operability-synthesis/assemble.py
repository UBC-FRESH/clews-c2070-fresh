"""TASK 1 - assemble one row per unit and verify the summary figures.

Writes units.csv, units.json and verification.txt under this directory.
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from sources import ENVELOPE_DEFINITION, Unit, parse_all  # noqa: E402
from stats import describe  # noqa: E402

OUT = Path(__file__).parent

# The summary the maintainer supplied, to be checked against the sources.
CLAIMED = {
    "ON": {"n": 39, "min": 0.2554, "median": 0.8780, "max": 0.9744},
    "QC": {"n": 54, "min": 0.251, "median": 0.725, "max": 1.153},
    "MB": {"n": 17, "min": 0.0000, "median": 0.578, "max": 0.9671},
    "BC": {"n": 37, "min": 0.0449, "median": 0.381, "max": 0.9022},
}

COLUMNS = [
    "province", "unit_code", "unit_name", "figure_ha", "envelope_ha", "ratio",
    "definition_key", "definition_label", "definition_family",
    "source_document", "source_table", "vintage",
    "survived_envelope_check", "gross_area_ha", "envelope_share_of_gross",
    "treed_ha", "excluded_ha",
]


def unit_row(u: Unit) -> dict[str, object]:
    return {
        "province": u.province,
        "unit_code": u.unit_code,
        "unit_name": u.unit_name,
        "figure_ha": u.figure_ha,
        "envelope_ha": u.envelope_ha,
        "ratio": u.ratio,
        "definition_key": u.definition_key,
        "definition_label": u.definition_label,
        "definition_family": u.definition_family,
        "source_document": u.source_document,
        "source_table": u.source_table,
        "vintage": u.vintage,
        "survived_envelope_check": u.survived_envelope_check,
        "gross_area_ha": u.gross_area_ha,
        "envelope_share_of_gross": u.envelope_share_of_gross,
        "treed_ha": u.treed_ha,
        "excluded_ha": u.excluded_ha,
    }


def write_table(units: list[Unit]) -> None:
    rows = [unit_row(u) for u in units]
    with (OUT / "units.csv").open("w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)

    payload = {
        "envelope_definition": ENVELOPE_DEFINITION,
        "unit_count": len(units),
        "units": [
            {**unit_row(u),
             "definition_text": u.definition_text,
             "mf_class_ha": u.mf_class_ha,
             "extra": u.extra}
            for u in units
        ],
    }
    (OUT / "units.json").write_text(json.dumps(payload, indent=2, default=str))


def verify(units: list[Unit]) -> list[str]:
    """Compare the maintainer's summary with what the sources actually say."""
    lines: list[str] = []
    by_province: dict[str, list[Unit]] = {}
    for u in units:
        by_province.setdefault(u.province, []).append(u)

    lines.append("SUMMARY VERIFICATION (ratio = figure taken / national envelope)")
    lines.append("=" * 78)
    for province, claimed in CLAIMED.items():
        got = describe([u.ratio for u in by_province[province]])
        lines.append(f"\n{province}")
        for field in ("n", "min", "median", "max"):
            want, have = claimed[field], got[field]
            if field == "n":
                ok = int(want) == int(have)
                lines.append(f"  n       claimed {want:>8}  source {have:>8}  {'OK' if ok else 'DISAGREES'}")
                continue
            ok = abs(want - have) < 5e-4
            lines.append(f"  {field:<7} claimed {want:>8.4f}  source {have:>8.4f}  "
                         f"{'OK' if ok else 'DISAGREES'}")

    lines.append("")
    lines.append("UNITS WHOSE FIGURE DID NOT SURVIVE THE EXCEEDS-THE-ENVELOPE CHECK")
    lines.append("=" * 78)
    failed = [u for u in units if not u.survived_envelope_check]
    if not failed:
        lines.append("  none")
    for u in failed:
        lines.append(f"  {u.key:<12} {u.unit_name[:34]:<34} ratio {u.ratio:.4f}  "
                     f"figure {u.figure_ha:,.1f} ha  envelope {u.envelope_ha:,.1f} ha")
    lines.append(f"  total failing: {len(failed)} of {len(units)}")

    lines.append("")
    lines.append("RATIO IDENTITY CHECK (ratio == figure / envelope, tolerance 1e-12)")
    lines.append("=" * 78)
    worst = max(abs(u.figure_ha / u.envelope_ha - u.ratio) for u in units)
    lines.append(f"  max |figure/envelope - ratio| over all 147 units = {worst:.3e}")

    lines.append("")
    lines.append("DEFINITIONS IN USE")
    lines.append("=" * 78)
    by_def: dict[str, list[Unit]] = {}
    for u in units:
        by_def.setdefault(u.definition_key, []).append(u)
    for key in sorted(by_def, key=lambda k: (by_def[k][0].province, k)):
        members = by_def[key]
        lines.append(f"  {key:<26} n={len(members):>3}  provinces="
                     f"{sorted({m.province for m in members})}  "
                     f"median ratio={describe([m.ratio for m in members])['median']:.4f}")
        lines.append(f"      label: {members[0].definition_label}")

    return lines


def main() -> None:
    units = parse_all()
    write_table(units)
    lines = verify(units)
    (OUT / "verification.txt").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))
    print(f"\nwrote {OUT/'units.csv'}, {OUT/'units.json'}, {OUT/'verification.txt'}")


if __name__ == "__main__":
    main()
