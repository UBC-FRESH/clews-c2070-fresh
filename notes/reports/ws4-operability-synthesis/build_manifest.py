"""Record the payloads this study reads but does not commit.

Writes ``download_manifest.txt``: URL, size in bytes and sha256 for the plan PDFs,
the Ontario CSVs, the Quebec shapefiles and the four province artifacts that
``citations.json`` points into.  Nothing listed here is committed, so every figure
in ``REPORT.md`` that rests on one of these payloads is checkable by re-fetching it
and comparing the digest.

The digest is computed from the bytes on disk.  Where an artifact already records a
digest, that digest is compared and a mismatch is a hard failure.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from sources import BC_JSON, MB_JSON, ON_JSON, QC_JSON  # noqa: E402

OUT = Path(__file__).parent
SCRATCH = Path("/tmp/opencode")

ONTARIO_DOCS = SCRATCH / "on_fmu/docs"
MANITOBA_DOCS = SCRATCH / "mb_operable"
QUEBEC_SHAPES = SCRATCH / "qc_bfec/shapes"
QUEBEC_UA_DOCS = SCRATCH / "qc_bfec/ua"
ONTARIO_CSV_DIR = SCRATCH / "nonbc_landbase/docs"

# The two Ontario open-data CSVs.  Their URLs and expected digests are copied from
# notes/reports/ws4-non-bc-harvestable-share/download_manifest.txt, which recorded
# the same payloads; the digest is re-checked against the bytes on disk here.
ONTARIO_CSVS = [
    ("on_fri_summary_fmudetails.csv",
     "https://data.ontario.ca/dataset/6889a142-7a14-4998-9095-5332bac40703/resource/"
     "f94ebc3e-71ce-4706-9603-abe1ac340448/download/fmudetails.csv",
     "865e5fbff891ad80a39129ab236356ccabbe25c130c28756f35ba1aadc05c065"),
    ("on_aha_ahv.csv",
     "https://data.ontario.ca/dataset/6889a142-7a14-4998-9095-5332bac40703/resource/"
     "7501f840-b983-4132-85d2-ab3a39422de0/download/aha_ahv.csv",
     "f2f9be33841a78e0929110dd2233e6d117920557ad5b4b44d291395211b7f769"),
]

VECTOR_SUFFIXES = (".shp", ".shx", ".prj")
URL_NOT_RECORDED = "(url not recorded by the fetch)"


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 22), b""):
            digest.update(block)
    return digest.hexdigest()


def row(path: Path, url: str, expected: str | None = None) -> str:
    """One manifest line; fails loudly when a recorded digest disagrees with the bytes."""
    actual = sha256_of(path)
    if expected is not None and expected != actual:
        raise ValueError(f"digest mismatch for {path}: artifact says {expected}, disk says {actual}")
    return f"{path.stat().st_size:>12}  {actual}  {url}  {path}"


def section(title: str, lines: list[str]) -> list[str]:
    total = sum(int(line.split()[0]) for line in lines)
    return [f"# {title}", f"# {len(lines)} payload(s), {total:,} bytes", "#", *lines, "#"]


def ontario_pdf_lines() -> list[str]:
    rows = json.loads(ON_JSON.read_text())
    lines: list[str] = []
    for record in rows:
        plan = record["plan"]
        for url_key, digest_key, name in (
                ("tables_url", "tables_sha256", "Final_Plan_Tables__Tables.pdf"),
                ("plan_text_url", "plan_text_sha256", "Final_Plan_Text__Plan_Text.pdf")):
            path = ONTARIO_DOCS / record["key"] / name
            if not path.is_file():
                raise FileNotFoundError(f"Ontario plan document missing on disk: {path}")
            lines.append(row(path, plan[url_key], plan[digest_key]))
    return lines


def manitoba_urls() -> dict[str, str]:
    """Basename -> URL, from every document the Manitoba artifact names."""
    artifact = json.loads(MB_JSON.read_text())
    entries = list(artifact["units"]) + list(artifact["aggregates"])
    urls: dict[str, str] = {}
    for entry in entries:
        candidates = [entry["chosen"]] + list(entry.get("rejected", []))
        for candidate in candidates:
            url = candidate.get("url")
            if url and url.endswith(".pdf"):
                urls.setdefault(Path(url).name, url)
    return urls


def manitoba_pdf_lines() -> list[str]:
    urls = manitoba_urls()
    lines: list[str] = []
    for path in sorted(MANITOBA_DOCS.rglob("*.pdf")):
        lines.append(row(path, urls.get(path.name, URL_NOT_RECORDED)))
    return lines


def ontario_csv_lines() -> list[str]:
    lines: list[str] = []
    for name, url, expected in ONTARIO_CSVS:
        path = ONTARIO_CSV_DIR / name
        if not path.is_file():
            raise FileNotFoundError(f"Ontario CSV missing on disk: {path}")
        lines.append(row(path, url, expected))
    return lines


def quebec_shape_lines() -> list[str]:
    lines: list[str] = []
    for unit_dir in sorted(p for p in QUEBEC_SHAPES.iterdir() if p.is_dir()):
        fetched = json.loads((unit_dir / "fetched.json").read_text())
        url = fetched["url"]
        members = [p for p in sorted(unit_dir.iterdir())
                   if p.suffix in VECTOR_SUFFIXES]
        if not members:
            raise ValueError(f"no vector payload under {unit_dir}")
        for member in members:
            lines.append(row(member, url))
    return lines


def province_artifact_lines() -> list[str]:
    return [row(path, "(local scratch artifact; no public URL)") for path in
            (ON_JSON, QC_JSON, MB_JSON, BC_JSON)]


def quebec_ua_pdf_lines() -> list[str]:
    """The unites d'amenagement boundary documentation; no number here depends on it."""
    paths = sorted(QUEBEC_UA_DOCS.rglob("*.pdf"))
    if not paths:
        raise FileNotFoundError(f"no Quebec UA document under {QUEBEC_UA_DOCS}")
    return [row(path, URL_NOT_RECORDED) for path in paths]


def main() -> None:
    blocks = [
        ["# Acquired-payload manifest - P10 operability synthesis, four provinces",
         "# Measured with stat(1) and sha256sum(1) against the payloads on disk.  None of these",
         "# payloads is committed here.  Every fetch was a plain HTTPS GET: no credentials, no",
         "# login, no approval gate.",
         "#",
         "# columns: bytes, sha256, url, local path",
         "#"],
        section("Ontario forest management plan documents (Tables and Plan Text, per FMU)",
                ontario_pdf_lines()),
        section("Manitoba forest management plan and wood supply analysis documents",
                manitoba_pdf_lines()),
        section("Ontario open-data CSVs", ontario_csv_lines()),
        section("Quebec unites d'amenagement shapefiles, extracted from the MRNF diffusion bundles",
                quebec_shape_lines()),
        section("Quebec unites d'amenagement boundary documentation (no number depends on these)",
                quebec_ua_pdf_lines()),
        section("Province artifacts that citations.json points into", province_artifact_lines()),
    ]
    text = "\n".join(line for block in blocks for line in block) + "\n"
    (OUT / "download_manifest.txt").write_text(text)
    print(f"wrote {OUT / 'download_manifest.txt'}")
    for block in blocks[1:]:
        print(f"  {block[0][2:]}  {block[1][2:]}")


if __name__ == "__main__":
    main()
