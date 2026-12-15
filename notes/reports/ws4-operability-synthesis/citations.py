"""Build a citation index: source file path and line number for every unit and
for every summary line quoted in the report.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from sources import parse_all  # noqa: E402

OUT = Path(__file__).parent

SOURCE_FILES = {
    "ON": "/tmp/opencode/on_fmu/ontario_fmu_operable_area.json",
    "QC": "/tmp/opencode/qc_bfec/report/qc_bfec_operable_by_unit.json",
    "MB": "/tmp/opencode/mb_operable/fmu_operable_table.json",
    "BC": "/tmp/opencode/bc_scale/report.json",
}

# Where the unit's record starts in its source file, keyed by a string that is
# unique to that record.
ANCHORS = {
    "ON": lambda u: f'"fmu_code": "{u.unit_code}"',
    "QC": lambda u: f'"unit": "{u.unit_code}"',
    "MB": lambda u: f'"key": "{u.key}"',
    "BC": lambda u: f'"{u.unit_code}": {{',
}


def first_line_containing(path: str, needle: str, after: int = 0) -> int:
    for number, line in enumerate(Path(path).read_text().splitlines(), start=1):
        if number > after and needle in line:
            return number
    raise ValueError(f"{needle!r} not found in {path} after line {after}")


def main() -> None:
    units = parse_all()
    index = {}
    for u in units:
        path = SOURCE_FILES[u.province]
        anchor = ANCHORS[u.province](u)
        if u.province == "BC":
            # task3_shares is keyed by TSA code; find the block inside it.
            start = first_line_containing(path, '"task3_shares"')
            line = first_line_containing(path, anchor, after=start)
        else:
            line = first_line_containing(path, anchor)
        index[u.key] = {"source": path, "line": line}

    (OUT / "citations.json").write_text(json.dumps(index, indent=2))
    print(f"indexed {len(index)} units -> {OUT/'citations.json'}")
    for key in ("ON-035", "ON-490", "QC-08751", "QC-09352", "MB-60", "MB-14", "BC-04"):
        print(f"  {key}: {index[key]['source']}:{index[key]['line']}")


if __name__ == "__main__":
    main()
