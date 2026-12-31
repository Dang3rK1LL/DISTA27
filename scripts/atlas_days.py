"""Inventory all links drawn over a GTFS calendar. Does not run any trains."""

import argparse
import csv
from collections import Counter
from pathlib import Path

from dista.gtfs import DEFAULT_DATA, load
from dista.network import build
from scripts.coverage import expand_calendar


def inventory(folder, output):
    calendar = expand_calendar(folder)
    seen, lines = {}, {}
    observations = []
    for day, services in sorted(calendar.items()):
        key = frozenset(services)
        if key not in seen:
            table = load(day.isoformat(), folder)
            net = build(table)
            assert table.trains.keys() == net.trains.keys()
            for train_id, train in net.trains.items():
                calls = tuple(c for c in train.calls if c.published)
                if calls != table.trains[train_id].calls:
                    raise ValueError(f"{day} {train_id} lost a timetable call")
            for (u, v), link in net.links.items():
                a, b = net.stations[u], net.stations[v]
                row = (u, v, a.name, b.name, a.lat, a.lon, b.lat, b.lon, link.length, link.evidence)
                lines.setdefault(row, day)
            seen[key] = (
                net.audit["trains"],
                net.audit["calls"],
                tuple(sorted("|".join(p) for p in net.links)),
            )
        trains, calls, links = seen[key]
        observations.append((day, trains, calls, len(links), " ".join(links)))
        if len(observations) % 20 == 0 or len(observations) == 1:
            print(day, len(observations), len(lines), flush=True)
    output.mkdir(exist_ok=True, parents=True)
    with (output / "inventory.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow("a b from to lat1 lon1 lat2 lon2 length geometry first_day".split())
        for row, day in sorted(lines.items()):
            writer.writerow([*row, day])
    with (output / "days.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow("date trips calls links pairs".split())
        writer.writerows(observations)
    counts = Counter(k for *_, pairs in observations for k in pairs.split())
    print(
        len(observations),
        "days,",
        len(counts),
        "unique links,",
        sum(row[1] for row in observations),
        "journeys",
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--output", type=Path, default=Path("output/atlas"))
    args = cli.parse_args()
    inventory(DEFAULT_DATA, args.output)
