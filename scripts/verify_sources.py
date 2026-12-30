"""Check the local evidence archive against the published file list."""

import argparse
import csv
import hashlib
import json
import re
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as src:
        yield from csv.DictReader(src)


def citations(data):
    """Yield the cited page range and the physical marks to look for."""
    for row in rows(data / "block_limits.csv"):
        for end in ("start", "end"):
            yield row[end + "_doc"], row[end + "_page"], [row[end + "_m"]]
    for row in rows(data / "block_posts.csv"):
        marks = (row["forward_m"] + " " + row["reverse_m"]).split()
        yield row["source"], row["pages"], [m for m in marks if m.isdecimal()]
    if (data / "station_signals.csv").is_file():
        for row in rows(data / "station_signals.csv"):
            yield row["source"], row["page"], [row["chainage_m"]]


def check_pages(files, data):
    """Check page existence and chainage text, not its operating meaning."""
    import pypdfium2 as pdf

    lookups = defaultdict(list)
    for code, pages, marks in citations(data):
        lookups[code].append((pages, marks))
    count = 0
    for code, queries in lookups.items():
        with pdf.PdfDocument(files[code]) as book:
            cache = {}
            for pages, marks in queries:
                limits = [int(p) for p in pages.split("-")]
                if not 1 <= limits[0] <= limits[-1] <= len(book):
                    raise ValueError(f"{code}: no such PDF pages {pages}")
                for page in range(limits[0], limits[-1] + 1):
                    if page not in cache:
                        obj = book[page - 1]
                        content = obj.get_textpage().get_text_range()
                        obj.close()
                        cache[page] = re.sub(r"\s", "", content)
                for mark in marks:
                    metres = int(mark)
                    value = f"{metres // 100}+{metres % 100:02d}"
                    if not any(value in cache[p] for p in range(limits[0], limits[-1] + 1)):
                        raise ValueError(f"{code} p. {pages}: cannot find {value}")
                    count += 1
    print(f"Found {count:,} cited positions, including repeated endpoints.")


def verify(folder, *, pages=False):
    data = ROOT / "data"
    sources = {}
    files = {}
    archive = list(rows(ROOT / "docs" / "source-files.csv"))
    for item in archive:
        path = (folder / item["path"]).resolve()
        if not path.is_relative_to(folder.resolve()):
            raise ValueError(f"Outside the archive: {path}")
        with path.open("rb") as src:
            actual = hashlib.file_digest(src, "sha256").hexdigest()
        if actual != item["sha256"] or path.stat().st_size != int(item["bytes"]):
            raise ValueError(f"File has changed: {path}")
        sources[item["source"], actual] = path

    for name in ("block_sources", "station_sources"):
        register = data / (name + ".json")
        if not register.is_file():
            continue
        for key, info in json.loads(register.read_text(encoding="utf-8-sig")).items():
            file = sources.get((info["url"], info["sha256"]))
            if not file or files.setdefault(key, file) != file:
                raise ValueError(f"Missing or conflicting reference {key} in {register}")
    documents = sum(bool(r["pages"]) for r in archive)
    print(f"Verified {len(archive):,} files including {documents:,} PDFs by SHA-256.")
    if pages:
        check_pages(files, data)
        # A grade interval can be cut at a station limit documented in
        # another book. Repeat the intersection instead of searching for
        # a cut point on the gradient page.
        from scripts.slopes import extract

        slopes = [list(map(str, r)) for r in extract(folder / "mav")]
        stored = [list(r.values()) for r in rows(data / "grades.csv")]
        if sorted(slopes) != sorted(stored):
            raise ValueError("The grade table differs from the archived sources")
        print(f"Reproduced {len(slopes):,} signed grade intervals.")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path, default=ROOT / "evidence", nargs="?")
    cli.add_argument("--pages", action="store_true", help="Check PDF marks using pypdfium2")
    options = cli.parse_args()
    verify(options.folder, pages=options.pages)
