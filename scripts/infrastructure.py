"""Rebuild station classifications from the VPE 2025/26 amendment 10B archive.

Optional maintenance tool. The simulator reads the small checked-in crosswalk.
Usage: python -m scripts.infrastructure PATH_TO_10B_ZIP
"""

import csv
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import pypdfium2 as pdf

from dista.gtfs import DEFAULT_DATA, rows


def normalize(s):
    return " ".join(unicodedata.normalize("NFC", s).strip().casefold().split())


def annex(archive, prefix, operator):
    matches = [
        p
        for p in archive.namelist()
        if p.split("/")[-1].startswith(prefix)
        and operator in p
        and "korr" not in p
        and p.endswith(".pdf")
        and (operator == "GYSEV" or p.endswith("_10B.pdf"))
    ]
    if len(matches) != 1:
        raise ValueError(f"Expected one clean {prefix} table for {operator}")
    return pdf.PdfDocument(BytesIO(archive.read(matches[0])))


def operating_points(archive, operator):
    # The PDF has no structural cells. Locate the five-digit operating code
    # and read only the name, meeting and following columns at the same height.
    gysev = operator == "GYSEV"
    name_x, meet_x, spacing_x, end_x, dy = (
        (74, 214, 232, 300, 1.15) if gysev else (101, 398, 426, 571, 2.3)
    )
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

                name = re.sub(r"\s+mrh\.$", "", cell(name_x, 126 if gysev else 195))
                meet = cell(meet_x, spacing_x)
                if meet not in ("igen", "nem"):
                    continue
                spacing = cell(spacing_x, end_x)
                rule = (
                    "station"
                    if spacing == "állomástávolságú"
                    else ("automatic" if spacing.startswith("önműködő térköz") else "")
                )
                line = cell(48, 65) if gysev else cell(40, 78)
                yield line, match[0], name, "meet" if meet == "igen" else "no_meet", rule, page_no


def halts(archive, operator):
    with annex(archive, "2.3.3", operator) as doc:
        for page_no, page in enumerate(doc, 1):
            for line in page.get_textpage().get_text_range().splitlines():
                match = re.match(r"^(?:\d+[\dA-Za-z/]*\s+){0,2}(.+?)\s+mh\.", line.strip())
                if match:
                    yield normalize(match[1]), "halt", "", page_no


def tariff_points(archive, operator):
    """Read tariff kilometres, not surveyed distances, from the clean tables."""
    gysev = operator == "GYSEV"
    prefix = "5.2-5" if gysev else "5.2-4"
    line_x, code_x, name_x, km_x, end_x, dy = (
        (72, 87, 104, 188, 207, 1.85) if gysev else (82, 110, 142, 322, 360, 3.8)
    )
    with annex(archive, prefix, operator) as doc:
        for page_no, page in enumerate(doc, 1):
            p = page.get_textpage()
            for match in re.finditer(r"\b\d{5}\b", p.get_text_range()):
                left, bottom, _, top = p.get_charbox(match.start())
                if not code_x <= left < name_x:
                    continue
                y = (bottom + top) / 2

                def cell(a, b):
                    return " ".join(p.get_text_bounded(a, y - dy, b, y + dy).split())

                line = cell(line_x, code_x)
                name = cell(name_x, km_x)
                km = cell(km_x, end_x).replace(",", ".")
                yield (
                    line,
                    match[0],
                    name,
                    round(float(km) * 1000),
                    f"{operator}/{prefix}/{page_no}",
                )


def line_records(archive, meetings):
    """Match only named GTFS locations and documented operating points."""
    stops = {normalize(r["stop_name"]): r for r in rows(DEFAULT_DATA, "stops")}
    for operator in ["MÁV", "GYSEV"]:
        groups = defaultdict(list)
        for line, code, name, mark, source in tariff_points(archive, operator):
            key = re.sub(r"\s+m(?:r)?h\..*", "", normalize(name))
            stop = stops.get(key)
            spacing, page = meetings.get((operator, line.casefold(), code, key), ("", ""))
            if stop:
                stop_id, name = stop["stop_id"], stop["stop_name"].strip()
            elif line == "135" and code in ("18540", "18552"):
                # Track count changes at these two junctions (annex 2.3.1 p.9).
                stop_id, spacing, page = "", "junction", "MÁV/2.3.1/9"
            elif page and not re.search(r"\bpvh\b|elágazás", key):
                stop_id = ""
            else:
                continue
            groups[line].append((operator, line, code, mark, stop_id, name, source, spacing, page))
        for group in groups.values():
            if sum(bool(r[4]) for r in group) >= 2:
                yield from group


def generate(archive_path):
    facts = defaultdict(list)
    meetings = {}
    with ZipFile(archive_path) as archive:
        for operator in ["MÁV", "GYSEV"]:
            for line, code, name, kind, rule, page in operating_points(archive, operator):
                source = f"{operator}/2.3.6-1/{page}"
                facts[name].append((kind, rule, source))
                if kind == "meet":
                    meetings[operator, line, code, name] = rule, source
            for name, kind, rule, page in halts(archive, operator):
                facts[name].append((kind, rule, f"{operator}/2.3.3/{page}"))
        lines = list(line_records(archive, meetings))

    result = []
    for stop in sorted(rows(DEFAULT_DATA, "stops"), key=lambda s: s["stop_id"]):
        matches = facts.get(normalize(stop["stop_name"]), [])
        kinds = {m[0] for m in matches}
        if not matches or ("meet" in kinds and len(kinds) > 1):
            continue
        rules = {m[1] for m in matches} - {""}
        result.append(
            (
                stop["stop_id"],
                stop["stop_name"].strip(),
                matches[0][0],
                next(iter(rules)) if len(rules) == 1 else "",
                "|".join(sorted({m[2] for m in matches})),
            )
        )
    if len(result) < 1050 or len(lines) < 1100:
        raise ValueError("Too few matching names. Check the edition and PDF layout.")
    with (DEFAULT_DATA / "operating_points.csv").open("w", encoding="utf-8", newline="") as out:
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(["stop_id", "name", "meeting", "spacing_hint", "source_pages"])
        writer.writerows(result)
    with (DEFAULT_DATA / "rail_lines.csv").open("w", encoding="utf-8", newline="") as out:
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(
            [
                "operator",
                "line",
                "code",
                "tariff_m",
                "stop_id",
                "name",
                "tariff_source",
                "spacing_hint",
                "meeting_source",
            ]
        )
        writer.writerows(lines)
    print(len(lines), "line points")
    print(Counter(r[2] for r in result), Counter(r[3] for r in result))


if __name__ == "__main__":
    generate(Path(sys.argv[1]))
