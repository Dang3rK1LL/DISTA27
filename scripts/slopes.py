"""Transcribe signed open-line grade intervals from the checked KÖFI editions.

Only the named pages and increasing chainage systems here are supported.
Rows with unclear signs or conflicting values are intentionally left out.
"""

import csv
import json
import re
import sys
from collections import defaultdict
from hashlib import sha256
from itertools import pairwise
from pathlib import Path

from dista.gtfs import DEFAULT_DATA

PAGES = {
    "1-east": [2, 3, 4],
    "1-centre": [2, 3],
    "2": [63],
    "30a": [59, 60],
    "40a": [57, 58],
    "80a": [52],
    "120a": [56],
}


def read_interval(text):
    """Treat the rise as positive. Reject incomplete or zero-length records."""
    text = text.replace("‰", "").strip()
    match = re.fullmatch(r"(\d+\+\d\d)\s+(\d+\+\d\d)\s+(.+)", text)
    if not match:
        return
    a, b = (int(m.replace("+", "")) for m in match.group(1, 2))
    value = match[3].replace(",", ".").replace(" ", "")
    if a >= b:
        return
    if re.fullmatch(r"-+\d+(?:\.\d+)?", value):
        grade = -float(value.lstrip("-"))
    elif re.fullmatch(r"\+?\d+(?:\.\d+)?-+", value) or re.fullmatch(r"\+\d+(?:\.\d+)?", value):
        grade = float(value.rstrip("-"))
    else:
        return
    if 0 < abs(grade) < 25:
        return a, b, grade


def reconcile(intervals):
    """Keep the non-conflicting parts of overlapping parallel-track entries."""
    marks = sorted({m for a, b, *_ in intervals for m in (a, b)})
    for start, end in pairwise(marks):
        covering = [(grade, page) for a, b, grade, page in intervals if a <= start and end <= b]
        if len({g for g, _ in covering}) == 1:
            yield start, end, *covering[0]


def extract(folder):
    import pypdfium2 as pdf

    sources = json.loads((DEFAULT_DATA / "block_sources.json").read_text(encoding="utf-8-sig"))
    blocks = {}
    with (DEFAULT_DATA / "block_posts.csv").open(encoding="utf-8-sig") as src:
        for r in csv.DictReader(src):
            blocks[r["from"], r["to"]] = r["source"]
    intervals = defaultdict(list)
    for code, pages in PAGES.items():
        doc = sources[code]
        path = folder / doc["url"].split("/")[-1]
        if sha256(path.read_bytes()).hexdigest() != doc["sha256"]:
            raise ValueError(f"Different edition of {code}")
        with pdf.PdfDocument(path) as book:
            for page in pages:
                route = code
                for text in book[page - 1].get_textpage().get_text_range().splitlines():
                    # The 30a and 40a instructions both cover the two
                    # connectors, each with its own kilometre system.
                    if code in {"30a", "40a"} and "között" in text:
                        route = code
                        if "Érd elágazás" in text:
                            route = "30M" if code == "40a" else None
                        elif "Érd alsó elágazás" in text:
                            route = "32" if code == "40a" else None
                    row = read_interval(text)
                    if row is None or not route:
                        continue
                    a, b, grade = row
                    intervals[route].append((a, b, grade, page))

    with (DEFAULT_DATA / "block_limits.csv").open(encoding="utf-8-sig") as src:
        for limits in csv.DictReader(src):
            pair = limits["from"], limits["to"]
            code = blocks[pair]
            group = code
            if pair == ("Érd elágazás", "Tárnok"):
                group = "30M"
            elif pair == ("Érd alsó elágazás", "Érd"):
                group = "32"
            elif pair == ("Szárliget", "Tatabánya"):
                # Use section 1's internally consistent table up to Tatabánya.
                code = group = "1-east"
            start, end = int(limits["start_m"]), int(limits["end_m"])
            for a, b, grade, page in reconcile(intervals[group]):
                left, right = max(start, a), min(end, b)
                if left < right:
                    yield [*pair, left, right, grade, code, page]


if __name__ == "__main__":
    rows = list(extract(Path(sys.argv[1])))
    with (DEFAULT_DATA / "grades.csv").open("w", encoding="utf-8", newline="") as out:
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(["from", "to", "start_m", "end_m", "per_mille", "source", "page"])
        writer.writerows(rows)
    print(len(rows), "intervals in", len({tuple(r[:2]) for r in rows}), "spans")
