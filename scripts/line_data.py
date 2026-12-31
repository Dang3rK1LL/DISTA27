"""Cross-check supplementary speed and gradient statistics without routing trains.

Usage: python -m scripts.line_data 10b.zip export-rinfkg.nq.gz
This optional utility uses pypdfium2. No geocoding or fuzzy name join.
"""

import argparse
import csv
import gzip
import re
from collections import defaultdict
from contextlib import contextmanager
from hashlib import file_digest
from itertools import pairwise
from pathlib import Path
from zipfile import ZipFile

from dista.gtfs import DEFAULT_DATA

ERA_HASH = "37ccfc46ab81e4953fb5cfa5a9ad149ad072c5fc9f95c8da4721fdad0e7c6725"
MAY_HASH = "eb7142ee4a07669a02e541abebf66fb439f5c11c5f0edc96865d6af41bef2b87"


@contextmanager
def infrastructure(path):
    """Choose the format by the verified edition. Neither companion graph is RINF."""
    with path.open("rb") as stream:
        digest = file_digest(stream, "sha256").hexdigest()
    if digest == ERA_HASH:
        with gzip.open(path) as stream:
            yield "24899606", stream
    elif digest == MAY_HASH:
        with ZipFile(path) as archive, archive.open("rinfplus-kg-20260503.nq") as stream:
            yield "20012690", stream
    else:
        raise ValueError("Use the RINF file from Zenodo record 24899606 or 20012690")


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


def hungarian_rows(stream):
    """Both editions use graph 0055. In v12 its statements are interleaved."""
    suffix = b" <http://data.europa.eu/949/graph/0055> ."
    while chunk := stream.read(8 * 1024 * 1024):
        chunk += stream.readline()
        start = 0
        while (end := chunk.find(suffix, start)) != -1:
            left = chunk.rfind(b"\n", 0, end) + 1
            start = end + len(suffix)
            if chunk[start : start + 1] in (b"", b"\n", b"\r"):
                yield chunk[left:end].split(b" ", 2)


def hu_graph(stream):
    base = b"<http://data.europa.eu/949/"
    for subject, predicate, obj in hungarian_rows(stream):
        if not subject.startswith(base) or not predicate.startswith(base):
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


def attach(rows, peaks, speeds, record):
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
                record if key in speeds else "",
            ]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("vpe", type=Path)
    parser.add_argument("era", type=Path)
    parser.add_argument("--output", type=Path, default=DEFAULT_DATA / "line_evidence.csv")
    args = parser.parse_args()
    with infrastructure(args.era) as (record, stream):
        speeds = speed_records(hu_graph(stream))
        if not speeds:
            raise ValueError("No matching Hungarian infrastructure sections")
    with ZipFile(args.vpe) as archive:
        peaks = {k: v for op in ("MÁV", "GYSEV") for k, v in official_slopes(archive, op)}
    with (DEFAULT_DATA / "rail_lines.csv").open(encoding="utf-8-sig", newline="") as stream:
        rows = list(attach(csv.DictReader(stream), peaks, speeds, record))
    print(
        "Zenodo",
        record,
        "·",
        len(speeds),
        "Hungarian sections ·",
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
                "era_record",
            ]
        )
        out.writerows(rows)


if __name__ == "__main__":
    main()
