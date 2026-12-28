"""Rebuild station classifications from the VPE 2025/26 amendment 10B archive.

Optional maintenance tool. The simulator reads the small checked-in crosswalk.
Usage: python -m scripts.infrastructure PATH_TO_10B_ZIP
"""
from collections import Counter, defaultdict
import csv
from io import BytesIO
from pathlib import Path
import re
import sys
import unicodedata
from zipfile import ZipFile

import pypdfium2 as pdf

from dista.gtfs import DEFAULT_DATA, rows


def normalize(s):
    return " ".join(unicodedata.normalize("NFC", s).strip().casefold().split())


def annex(archive, prefix, operator):
    matches = [p for p in archive.namelist() if p.split("/")[-1].startswith(prefix)
               and operator in p and "korr" not in p and p.endswith(".pdf")
               and (operator == "GYSEV" or p.endswith("_10B.pdf"))]
    if len(matches) != 1:
        raise ValueError(f"Expected one clean {prefix} table for {operator}")
    return pdf.PdfDocument(BytesIO(archive.read(matches[0])))


def operating_points(archive, operator):
    # The PDF has no structural cells. Locate the five-digit operating code
    # and read only the name, meeting and following columns at the same height.
    gysev = operator == "GYSEV"
    name_x, meet_x, spacing_x, end_x, dy = (
        (74, 214, 232, 300, 1.15) if gysev else (101, 398, 426, 571, 2.3))
    with annex(archive, "2.3.6-1", operator) as doc:
        for page_no, page in enumerate(doc, 1):
            p = page.get_textpage()
            for match in re.finditer(r"\b\d{5}\b", p.get_text_range()):
                left, bottom, _, top = p.get_charbox(match.start())
                if not name_x - (14 if gysev else 27) <= left < name_x:
                    continue
                y = (bottom + top) / 2

                def cell(a, b):
                    return normalize(p.get_text_bounded(a, y - dy, b, y + dy))

                name = cell(name_x, 126 if gysev else 195)
                meet = cell(meet_x, spacing_x)
                if meet not in ("igen", "nem"):
                    continue
                spacing = cell(spacing_x, end_x)
                rule = "station" if spacing == "állomástávolságú" else (
                    "automatic" if spacing.startswith("önműködő térköz") else "")
                yield name, "meet" if meet == "igen" else "no_meet", rule, page_no


def halts(archive, operator):
    with annex(archive, "2.3.3", operator) as doc:
        for page_no, page in enumerate(doc, 1):
            for line in page.get_textpage().get_text_range().splitlines():
                match = re.match(r"^(?:\d+[\dA-Za-z/]*\s+){0,2}(.+?)\s+mh\.", line.strip())
                if match:
                    yield normalize(match[1]), "halt", "", page_no


def generate(archive_path):
    facts = defaultdict(list)
    with ZipFile(archive_path) as archive:
        for operator in ["MÁV", "GYSEV"]:
            for name, kind, rule, page in operating_points(archive, operator):
                facts[name].append((kind, rule, f"{operator}/2.3.6-1/{page}"))
            for name, kind, rule, page in halts(archive, operator):
                facts[name].append((kind, rule, f"{operator}/2.3.3/{page}"))

    result = []
    for stop in sorted(rows(DEFAULT_DATA, "stops"), key=lambda s: s["stop_id"]):
        matches = facts.get(normalize(stop["stop_name"]), [])
        kinds = {m[0] for m in matches}
        if not matches or ("meet" in kinds and len(kinds) > 1):
            continue
        rules = {m[1] for m in matches} - {""}
        result.append((stop["stop_id"], stop["stop_name"].strip(), matches[0][0],
                       next(iter(rules)) if len(rules) == 1 else "",
                       "|".join(sorted({m[2] for m in matches}))))
    if len(result) < 1050:
        raise ValueError("Too few matching names. Check the edition and PDF layout.")
    with (DEFAULT_DATA / "operating_points.csv").open("w", encoding="utf-8", newline="") as out:
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(["stop_id", "name", "meeting", "spacing_hint", "source_pages"])
        writer.writerows(result)
    print(Counter(r[2] for r in result), Counter(r[3] for r in result))


if __name__ == "__main__":
    generate(Path(sys.argv[1]))
