"""Cross-check supplementary speed and gradient statistics without routing trains.

Usage: python -m scripts.line_data 10b.zip rinfplus-kg-20260503.nq.zip
This optional utility uses pypdfium2. No geocoding or fuzzy name join.
"""

import argparse
import csv
import re
from collections import defaultdict
from hashlib import file_digest
from itertools import pairwise
from pathlib import Path
from zipfile import ZipFile

from dista.gtfs import DEFAULT_DATA

ERA_HASH = "eb7142ee4a07669a02e541abebf66fb439f5c11c5f0edc96865d6af41bef2b87"


def official_slopes(archive, operator):
    """Match both ends of a VPE interval to cross-check its directional maxima."""
    from scripts.infrastructure import annex, normalize

    gysev = operator == "GYSEV"
    name_x, code_x, line_x, dy = (74, 65, 48, 1.15) if gysev else (101, 78, 40, 2.3)
    # First four columns are the rise and fall maxima, each in both directions.
    ends = (301, 313, 326, 338, 350) if gysev else (571, 598, 625, 652, 678)
    previous = None
    with annex(archive, "2.3.6-1", operator) as doc:
        for i, page in enumerate(doc, 1):
            p = page.get_textpage()
            for match in re.finditer(r"\b\d{5}\b", p.get_text_range()):
                left, bottom, _, top = p.get_charbox(match.start())
                if not name_x - (14 if gysev else 27) <= left < name_x:
                    continue
                y = (bottom + top) / 2

                def cell(a, b):
                    return normalize(p.get_text_bounded(a, y - dy, b, y + dy))

                def value(a, b):
                    x = cell(a, b).replace(",", ".")
                    if re.fullmatch(r"\d+(?:\.\d+)?", x) and 0 <= float(x) <= 50:
                        return float(x)

                line = cell(line_x, code_x)
                up, back_up, down, back_down = (value(a, b) for a, b in pairwise(ends))
                if previous:
                    nr, code, rise, fall, pg = previous
                    if (
                        nr == line
                        and nr
                        and rise is not None
                        and fall is not None
                        and (rise, fall) == (back_down, back_up)
                    ):
                        page_ids = str(pg) if pg == i else f"{pg}-{i}"
                        yield (
                            (operator, nr, code, match[0]),
                            (rise, fall, f"{operator}/2.3.6-1/{page_ids}"),
                        )
                previous = line, match[0], up, down, i


def hu_graph(stream):
    """The May 2026 archive uses the 0055 graph for Hungarian infrastructure."""
    base = b"<http://data.europa.eu/949/"
    suffix = b" <http://data.europa.eu/949/graph/0055> ."
    while chunk := stream.read(8 * 1024 * 1024):
        chunk += stream.readline()
        if suffix not in chunk:
            continue
        for line in chunk.split(b"\n"):
            if not line.endswith(suffix) or not line.startswith(base):
                continue
            subject, predicate, obj = line[: -len(suffix)].split(b" ", 2)
            if not predicate.startswith(base):
                continue
            predicate = predicate[len(base) : -1]
            if predicate not in {
                b"uopid",
                b"nationalLine",
                b"lineId",
                b"opStart",
                b"opEnd",
                b"hasPart",
                b"maximumPermittedSpeed",
            }:
                continue
            value = obj[len(base) : -1] if obj.startswith(base) else obj.split(b"^^")[0].strip(b'"')
            yield subject[len(base) : -1].decode(), predicate.decode(), value.decode()


def speed_records(triples):
    """Keep only unambiguous sections with one positive speed on every track."""
    records = defaultdict(dict)
    tracks = defaultdict(set)
    ambiguous = set()
    for subject, key, value in triples:
        if key == "hasPart":
            if subject.startswith("sectionOfLine/") and value.startswith("track/"):
                tracks[subject].add(value)
        elif records[subject].setdefault(key, value) != value:
            ambiguous.add(subject)
    by_codes = defaultdict(list)
    for section, ids in tracks.items():
        item = records[section]
        try:
            a, b = item["opStart"], item["opEnd"]
            route = item["nationalLine"]
            endpoints = (records[a]["uopid"], records[b]["uopid"])
            if any(not re.fullmatch(r"HU55\d{5}", k) for k in endpoints):
                continue
            if ambiguous.intersection([a, b, route, section, *ids]):
                continue
            codes = tuple(k[4:] for k in endpoints)
            line = records[route]["lineId"].lower().split("/")[0]
            values = {int(records[k].get("maximumPermittedSpeed", 0)) for k in ids}
            speed = values.pop() if len(values) == 1 else 0
            key = line, tuple(sorted(codes))
            by_codes[key].append((speed, len(ids), section))
        except (KeyError, ValueError):
            continue
    return {k: v[0] for k, v in by_codes.items() if len(v) == 1 and 0 < v[0][0] <= 200}


def attach(rows, peaks, speeds):
    groups = defaultdict(list)
    for r in rows:
        groups[r["operator"], r["line"]].append(r)
    for (_, line), stations in groups.items():
        grade = {}
        anchors = [j for j, s in enumerate(stations) if s["meeting_source"]]
        for i, j in pairwise(anchors):
            a, b = stations[i], stations[j]
            manager = a["tariff_source"].split("/")[0]
            key = manager, line.casefold(), a["code"], b["code"]
            if key in peaks:
                for k in range(i, j):
                    grade[k] = (a["name"], b["name"], *peaks[key])
        for k, (a, b) in enumerate(pairwise(stations)):
            key = line.casefold(), tuple(sorted((a["code"], b["code"])))
            if k not in grade and key not in speeds:
                continue
            yield [
                line,
                a["code"],
                b["code"],
                a["name"],
                b["name"],
                a["stop_id"] or "vpe-" + a["code"],
                b["stop_id"] or "vpe-" + b["code"],
                *speeds.get(key, ("", "", "")),
                *grade.get(k, ("", "", "", "", "")),
            ]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("vpe", type=Path)
    parser.add_argument("era", type=Path)
    parser.add_argument("--output", type=Path, default=DEFAULT_DATA / "line_evidence.csv")
    args = parser.parse_args()
    with args.era.open("rb") as stream:
        if file_digest(stream, "sha256").hexdigest() != ERA_HASH:
            raise ValueError("Use the dated RINF archive from Zenodo record 20012690")
    with ZipFile(args.vpe) as archive:
        peaks = {k: v for op in ("MÁV", "GYSEV") for k, v in official_slopes(archive, op)}
    with ZipFile(args.era) as archive, archive.open("rinfplus-kg-20260503.nq") as stream:
        speeds = speed_records(hu_graph(stream))
    with (DEFAULT_DATA / "rail_lines.csv").open(encoding="utf-8-sig", newline="") as stream:
        rows = list(attach(csv.DictReader(stream), peaks, speeds))
    print(
        sum(bool(r[7]) for r in rows),
        "speed matches and",
        sum(bool(r[10]) for r in rows),
        "links with interval maxima",
    )
    with args.output.open("w", encoding="utf-8", newline="") as dest:
        out = csv.writer(dest, lineterminator="\n")
        out.writerow(
            [
                "line",
                "code_a",
                "code_b",
                "from",
                "to",
                "a",
                "b",
                "kmh",
                "reported_tracks",
                "rinf_id",
                "grade_from",
                "grade_to",
                "max_up",
                "max_down",
                "annex",
            ]
        )
        out.writerows(rows)


if __name__ == "__main__":
    main()
