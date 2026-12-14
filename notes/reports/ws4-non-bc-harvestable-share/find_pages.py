#!/usr/bin/env python3
"""Locate the pages of a downloaded plan PDF that carry a phrase.

Prints, per hit: the 1-based PDF page index, the printed page label found in
the page's own footer/header line, and the matching lines with context.
Read-only.  Writes nothing.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from pypdf import PdfReader

LABEL = re.compile(r"(?:FMP|Plan|Page|PAGE)\s*[0-9ivxIVX]+\s*$")


def page_label(text: str) -> str:
    """The printed page label, taken from the last non-empty line of the page."""
    for line in reversed([ln.strip() for ln in text.splitlines() if ln.strip()]):
        if LABEL.search(line):
            return line
        if len(line) > 80:
            break
    return ""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("phrase", nargs="+")
    parser.add_argument("--context", type=int, default=2)
    parser.add_argument("--max-hits", type=int, default=12)
    args = parser.parse_args()

    if not args.pdf.is_file():
        print(f"missing {args.pdf}", file=sys.stderr)
        return 1

    reader = PdfReader(args.pdf)
    print(f"{args.pdf.name}: {len(reader.pages)} pages")
    hits = 0
    for index, page in enumerate(reader.pages, start=1):
        text = page.extract_text() or ""
        if not any(phrase.lower() in text.lower() for phrase in args.phrase):
            continue
        hits += 1
        if hits > args.max_hits:
            print("... more hits suppressed")
            break
        lines = text.splitlines()
        print(f"\n=== PDF page {index} | label: {page_label(text)!r} ===")
        wanted = [
            i
            for i, line in enumerate(lines)
            if any(phrase.lower() in line.lower() for phrase in args.phrase)
        ]
        shown: set[int] = set()
        for i in wanted:
            for j in range(max(0, i - args.context), min(len(lines), i + args.context + 1)):
                if j in shown:
                    continue
                shown.add(j)
                print(f"  {j:3d}| {lines[j]}")
    if hits == 0:
        print("no page contains any phrase")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
