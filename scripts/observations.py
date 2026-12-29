"""Match a monthly vonat-keses.hu Feather file to the bundled GTFS.

This optional step needs pyarrow. Nothing here is loaded by the simulator.
Only timetable fields are allowed to determine which trains correspond.
"""

import argparse
import csv
import hashlib
import json
import unicodedata
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

from dista.gtfs import load

# The source truncates these two names at 30 characters. Each prefix is
# unique in the full stops.txt. Do not use approximate name matching.
TRUNCATED = {
    "Hódmezővásárhelyi Népkert vasú": "Hódmezővásárhelyi Népkert vasútállomás",
    "Hódmezővásárhely, Kálvin János": "Hódmezővásárhely, Kálvin János tér",
}


def name(value):
    value = unicodedata.normalize("NFC", value).strip()
    return " ".join(TRUNCATED.get(value, value).casefold().split())


def difference(actual, scheduled):
    """Signed seconds, correcting midnight for delays under twelve hours."""
    if actual is None:
        return None
    return int((actual - scheduled + 720) % 1440 - 720) * 60


def match(table, observed):
    endpoints = defaultdict(list)
    for k, train in table.trains.items():
        a, b = train.calls[0], train.calls[-1]
        key = (
            name(table.stations[a.station].name),
            a.departure // 60 % 1440,
            name(table.stations[b.station].name),
            b.arrival // 60 % 1440,
        )
        endpoints[key].append(k)

    matched = defaultdict(list)
    counts = Counter(gtfs_trips=len(table.trains), recorded_trips=len(observed))
    for rows in observed.values():
        a, b = rows[0], rows[-1]
        if a["Tipus"] != "InduloAllomas" or b["Tipus"] != "VegAllomas":
            counts["incomplete"] += 1
            continue
        key = (
            name(a["Allomas"]),
            a["Menetrend.szerint.1"],
            name(b["Allomas"]),
            b["Menetrend.szerint"],
        )
        candidates = endpoints.get(key, [])
        if len(candidates) != 1:
            counts["ambiguous_endpoints" if candidates else "no_endpoints"] += 1
            continue
        k = candidates[0]
        calls = table.trains[k].calls
        if len(calls) != len(rows) or any(
            name(table.stations[c.station].name) != name(r["Allomas"]) for c, r in zip(calls, rows)
        ):
            counts["different_stops"] += 1
            continue
        if any(
            r["Menetrend.szerint"] not in (None, c.arrival // 60 % 1440)
            or r["Menetrend.szerint.1"] not in (None, c.departure // 60 % 1440)
            for c, r in zip(calls, rows)
        ):
            counts["different_times"] += 1
            continue
        matched[k].append(rows)

    records = {}
    for k, options in matched.items():
        if len(options) != 1:
            counts["duplicate_observations"] += len(options)
            continue
        counts["matched"] += 1
        a, b = options[0][0], options[0][-1]
        start = difference(a["Tenyleges.1"], a["Menetrend.szerint.1"])
        end = difference(b["Tenyleges"], b["Menetrend.szerint"])
        if start is None:
            counts["missing_origin"] += 1
            continue
        counts["origins"] += 1
        counts["missing_terminal" if end is None else "scored"] += 1
        records[k] = (start, end)
    return records, counts


def read_month(path, output):
    import pyarrow.compute as pc
    import pyarrow.feather as feather

    columns = [
        "Datum",
        "Vonat",
        "Allomas",
        "Menetrend.szerint",
        "Menetrend.szerint.1",
        "Tenyleges",
        "Tenyleges.1",
        "Tipus",
    ]
    data = feather.read_table(path, columns=columns)
    audit = {}
    output.mkdir(parents=True, exist_ok=True)
    with (output / "matches.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["day", "trip_id", "origin_s", "terminal_s"])
        for day in sorted(pc.unique(data["Datum"]).to_pylist()):
            if not isinstance(day, date):
                raise ValueError("Expected service dates in Datum")
            observed = defaultdict(list)
            for record in data.filter(pc.equal(data["Datum"], day)).to_pylist():
                observed[record["Vonat"]].append(record)
            matches, audit[day.isoformat()] = match(load(day.isoformat()), observed)
            for k, (start, end) in sorted(matches.items()):
                writer.writerow([day, k, start, end])
            f.flush()
            print(day, len(matches), "recorded departures", flush=True)
    metadata = dict(
        source=path.name, sha256=hashlib.sha256(path.read_bytes()).hexdigest(), days=audit
    )
    (output / "matching.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")


def observations(folder):
    """Group matched (signed origin, signed terminal) in seconds by service date."""
    days = defaultdict(dict)
    with (folder / "matches.csv").open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            end = row["terminal_s"]
            days[row["day"]][row["trip_id"]] = (int(row["origin_s"]), int(end) if end else None)
    return dict(days)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("feather", type=Path)
    parser.add_argument("--output", type=Path, default=Path("output/observations"))
    args = parser.parse_args()
    read_month(args.feather, args.output)
