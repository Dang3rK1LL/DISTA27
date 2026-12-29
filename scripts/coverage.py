"""Check all dated train movements independently of dashboard visibility."""

import argparse
import csv
from collections import Counter
from datetime import date, timedelta
from itertools import pairwise
from pathlib import Path

from dista.gtfs import DEFAULT_DATA, load, rows, services
from dista.model import Settings, run
from dista.network import build, edge
from dista.server import timetable_payload


def expected_counts(folder):
    routes = {r["route_id"] for r in rows(folder, "routes") if r["route_type"] == "2"}
    trips = {
        t["trip_id"]: t["service_id"] for t in rows(folder, "trips") if t["route_id"] in routes
    }
    counts = Counter()
    with (folder / "stop_times.txt").open(encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f)
        i = next(reader).index("trip_id")
        for r in reader:
            if r:
                counts[r[i]] += 1
    return {k: (v, counts[k]) for k, v in trips.items()}


def check(day, expected, folder):
    active = services(folder, day)
    wanted = {
        k: count for k, (service, count) in expected.items() if service in active and count >= 2
    }
    if not wanted:
        return None
    net = build(load(day.isoformat(), folder))
    sent = timetable_payload(net)
    if set(sent["trains"]) != set(wanted):
        raise AssertionError(f"Trips lost or duplicated on {day}")
    used = Counter()
    for k, t in sent["trains"].items():
        if sum(c[3] for c in t["calls"]) != wanted[k]:
            raise AssertionError(f"Published call count changed for {k}")
        for a, b in pairwise(t["calls"]):
            used[edge(a[0], b[0])] += 1
    if set(used) != {(x[0], x[1]) for x in sent["links"]}:
        raise AssertionError("Browser network differs from the movements")
    row = dict(
        day=day,
        trips=len(wanted),
        calls=sum(wanted.values()),
        stops=net.audit["stations"],
        extra_points=net.audit["extra_points"],
        tariff_links=net.audit["tariff_links"],
        links=len(used),
        links_under_10=sum(i < 10 for i in used.values()),
        min_movements=min(used.values()),
        inferred_passes=net.audit["passes"],
    )
    for mode in ("fixed", "moving"):
        baseline = run(net, Settings(signal=mode))
        for k, events in baseline.events.items():
            delay = sum(
                e.wait
                + e.primary
                + e.background
                + e.incident
                + e.stop_loss
                + e.speed_loss
                + e.approach
                - e.recovered
                for e in events
            )
            if delay != baseline.terminal[k] or delay < 0:
                raise AssertionError(f"Delay accounting failed on {day}, trip {k}")
        row[mode + "_total_s"] = sum(baseline.terminal.values())
        row[mode + "_over_5m"] = sum(v > 300 for v in baseline.terminal.values())
        row[mode + "_max_s"] = max(baseline.terminal.values())
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA)
    parser.add_argument("--output", type=Path, default=Path("output/coverage.csv"))
    parser.add_argument("--start", default="2025-11-30")
    parser.add_argument("--end", default="2026-09-30")
    args = parser.parse_args()
    expected = expected_counts(args.data)
    args.output.parent.mkdir(exist_ok=True, parents=True)
    day = date.fromisoformat(args.start)
    total = 0
    with args.output.open("w", encoding="utf-8", newline="") as f:
        while day <= date.fromisoformat(args.end):
            row = check(day, expected, args.data)
            if row is not None:
                if not total:
                    writer = csv.DictWriter(f, fieldnames=row, lineterminator="\n")
                    writer.writeheader()
                writer.writerow(row)
                f.flush()
                total += 1
                if total % 25 == 0:
                    print(f"{day}   {total} service days checked", flush=True)
            else:
                print(f"{day}   no scheduled rail movements")
            day += timedelta(days=1)
    print(f"Verified {total} days. Results in {args.output}")


if __name__ == "__main__":
    main()
