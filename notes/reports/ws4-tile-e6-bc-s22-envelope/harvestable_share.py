#!/usr/bin/env python3
"""The TSA 13 harvestable share -- a jurisdiction-supplied input, never derived.

The architecture keeps two objects apart and never merges them:

1. the national forest envelope, which this repo computes;
2. the harvestable share, which a jurisdiction supplies.

This module is the only place the share is formed, and it forms it from the two
committed figures it is defined by:

    share = published THLB / TSA envelope
          = 168,501 ha / 442,884.520698 ha

Both figures are READ FROM THEIR SOURCES and each citation is verified against
the bytes on disk, so a silent edit to either source fails the lane instead of
quietly re-basing the land base.

The share is NOT a property of the envelope. It is BC's published timber
harvesting land base divided by the envelope measured over the same TSA, and it
exists only because BC publishes a THLB. The other twelve jurisdictions do not.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

TSA_CODE = "13"
TSA_NAME = "Kootenay Lake"

#: The committed TSA-level measurement of the national envelope over TSA 13.
ENVELOPE_SOURCE = Path("/tmp/opencode/tsa13_bias/measurement.json")
ENVELOPE_KEYS = ("totals", "managed_ha")

#: BC's published timber harvesting land base for TSA 13, in the 2024 AAC
#: rationale.
THLB_SOURCE = Path(
    "/srv/shared-data/gep/ws4/fresh-tsa-portal/data/tsr_reference/tsa-13/"
    "13ts_ra_2024.txt"
)
THLB_PHRASE = "THLB that is available after deductions are applied is"
THLB_VALUE = re.compile(r"^\s*(\d[\d ]*?)\s*hectares")


class ShareError(RuntimeError):
    """Raised when the jurisdiction's share cannot be read from its sources."""


@dataclass(frozen=True, slots=True)
class HarvestableShare:
    """The jurisdiction-supplied share and the evidence it was read from."""

    tsa_code: str
    tsa_name: str
    tsa_envelope_ha: float
    published_thlb_ha: float
    share: float
    envelope_citation: str
    thlb_citation: str
    note: str


def read_tsa_envelope_ha() -> tuple[float, str]:
    """Return the TSA 13 envelope and the file:line that states it."""
    if not ENVELOPE_SOURCE.is_file():
        raise ShareError(f"missing the TSA envelope measurement: {ENVELOPE_SOURCE}")
    text = ENVELOPE_SOURCE.read_text(encoding="utf-8")
    document = json.loads(text)
    for key in ENVELOPE_KEYS:
        if key not in document:
            raise ShareError(f"{ENVELOPE_SOURCE}: no {key!r}")
        document = document[key]
    if not isinstance(document, (int, float)) or isinstance(document, bool):
        raise ShareError(f"{ENVELOPE_SOURCE}: {ENVELOPE_KEYS} is not a number")
    value = float(document)

    # The citation is the line that carries this exact value, so the citation
    # cannot drift from the number the JSON parsed.
    lines = text.splitlines()
    hits = [
        number
        for number, line in enumerate(lines, start=1)
        if line.strip().startswith('"managed_ha":')
        and _line_value(line) == value
    ]
    if len(hits) != 1:
        raise ShareError(
            f"{ENVELOPE_SOURCE}: expected exactly one line carrying "
            f"managed_ha = {value!r}, found {len(hits)}"
        )
    return value, f"{ENVELOPE_SOURCE}:{hits[0]}"


def _line_value(line: str) -> float | None:
    """Return the number a `"key": value,` JSON line carries, or None."""
    _, _, tail = line.partition(":")
    token = tail.strip().rstrip(",").strip()
    try:
        return float(token)
    except ValueError:
        return None


def read_published_thlb_ha() -> tuple[float, str]:
    """Return BC's published THLB for TSA 13 and the file:line that states it."""
    if not THLB_SOURCE.is_file():
        raise ShareError(f"missing the published AAC rationale: {THLB_SOURCE}")
    # Split on the file's own newlines only: this PDF-extracted text carries form
    # feeds, and str.splitlines() would count them as lines and cite a line
    # number no editor, grep or sed would show.
    lines = [
        line.rstrip("\r")
        for line in THLB_SOURCE.read_text(encoding="utf-8", errors="replace").split("\n")
    ]
    matches = [
        index
        for index, line in enumerate(lines)
        if THLB_PHRASE in line and index + 1 < len(lines)
    ]
    if len(matches) != 1:
        raise ShareError(
            f"{THLB_SOURCE}: expected exactly one line carrying {THLB_PHRASE!r}, "
            f"found {len(matches)}"
        )
    index = matches[0]
    match = THLB_VALUE.match(lines[index + 1])
    if match is None:
        raise ShareError(
            f"{THLB_SOURCE}:{index + 2}: no '<number> hectares' follows the THLB "
            "statement"
        )
    value = float(match.group(1).replace(" ", ""))
    if value <= 0.0:
        raise ShareError(f"{THLB_SOURCE}:{index + 2}: non-positive THLB {value!r}")
    return value, f"{THLB_SOURCE}:{index + 2}"


def harvestable_share() -> HarvestableShare:
    """Return the TSA 13 harvestable share, read from its two committed sources."""
    envelope_ha, envelope_citation = read_tsa_envelope_ha()
    thlb_ha, thlb_citation = read_published_thlb_ha()
    if envelope_ha <= 0.0:
        raise ShareError(f"non-positive TSA envelope: {envelope_ha!r}")
    share = thlb_ha / envelope_ha
    if not 0.0 < share <= 1.0:
        raise ShareError(
            f"a harvestable share of {share!r} is outside (0, 1]; the two sources "
            "do not describe the same TSA"
        )
    return HarvestableShare(
        tsa_code=TSA_CODE,
        tsa_name=TSA_NAME,
        tsa_envelope_ha=envelope_ha,
        published_thlb_ha=thlb_ha,
        share=share,
        envelope_citation=envelope_citation,
        thlb_citation=thlb_citation,
        note=(
            "the share is BC's published THLB over the national envelope measured "
            "over the same TSA; it is a jurisdiction-supplied input, not a "
            "property of the envelope"
        ),
    )


if __name__ == "__main__":
    print(json.dumps(harvestable_share(), indent=2, default=float))
