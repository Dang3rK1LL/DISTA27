"""Check all dated train movements independently of dashboard visibility."""

import argparse
import csv
from collections import Counter, defaultdict
from datetime import date, timedelta
from itertools import pairwise
from pathlib import Path

from dista.gtfs import DEFAULT_DATA, load, rows, seconds
from dista.model import Settings, run
from dista.network import build, edge
from dista.occupancy import check_blocks
from dista.server import timetable_payload


def expected_counts(folder):
    routes = {r["route_id"] for r in rows(folder, "routes") if r["route_type"] == "2"}
    trips = {
        t["trip_id"]: t["service_id"] for t in rows(folder, "trips") if t["route_id"] in routes
    }
    calls = defaultdict(list)
    with (folder / "stop_times.txt").open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for r in reader:
            if r["trip_id"] in trips:
                calls[r["trip_id"]].append(
                    (
                        int(r["stop_sequence"]),
                        r["stop_id"],
                        seconds(r["arrival_time"]),
                        seconds(r["departure_time"]),
                    )
                )
    return {k: (v, [x[1:] for x in sorted(calls[k])]) for k, v in trips.items()}


def expand_calendar(folder):
    """Independently expand each service's dates, including exceptions."""
    calendar = defaultdict(set)
    if (folder / "calendar.txt").exists():
        for r in rows(folder, "calendar"):
            first = date.fromisoformat(r["start_date"])
            last = date.fromisoformat(r["end_date"])
            flags = [
                r[w] for w in "monday tuesday wednesday thursday friday saturday sunday".split()
            ]
            for offset in range((last - first).days + 1):
                day = first + timedelta(days=offset)
                if flags[day.weekday()] == "1":
                    calendar[day].add(r["service_id"])
    if (folder / "calendar_dates.txt").exists():
        for r in rows(folder, "calendar_dates"):
            services = calendar[date.fromisoformat(r["date"])]
            if r["exception_type"] == "1":
                services.add(r["service_id"])
            else:
                services.discard(r["service_id"])
    return calendar


def check(day, expected, folder, active, sample=False, inventory=None, profiles=False):
    wanted = {
        k: calls
        for k, (service, calls) in expected.items()
        if service in active and len(calls) >= 2
    }
    if not wanted:
        return None
    net = build(load(day.isoformat(), folder))
    sent = timetable_payload(net)
    if set(sent["trains"]) != set(wanted):
        raise AssertionError(f"Trips lost or duplicated on {day}")
    used = Counter()
    for k, t in sent["trains"].items():
        if [tuple(c[:3]) for c in t["calls"] if c[3]] != wanted[k]:
            raise AssertionError(f"Published stops or times changed for {k}")
        for a, b in pairwise(t["calls"]):
            used[edge(a[0], b[0])] += 1
    if set(used) != {(x[0], x[1]) for x in sent["links"]}:
        raise AssertionError("Browser network differs from the movements")
    if inventory is not None:
        for (u, v), link in net.links.items():
            a, b = net.stations[u], net.stations[v]
            row = (u, v, a.name, b.name, a.lat, a.lon, b.lat, b.lon, link.length, link.evidence)
            inventory.setdefault(row, day)
    row = dict(
        day=day,
        trips=len(wanted),
        calls=sum(map(len, wanted.values())),
        fewer_than_two_calls=net.audit["excluded"].get("fewer_than_two_calls", 0),
        stops=net.audit["stations"],
        extra_points=net.audit["extra_points"],
        tariff_links=net.audit["tariff_links"],
        registered_tracks=net.audit["capacity"].get("register", 0),
        links=len(used),
        links_under_10=sum(i < 10 for i in used.values()),
        min_movements=min(used.values()),
        inferred_passes=net.audit["passes"],
        documented_spans=net.audit["block_spans"].get("posts", 0),
        spans_with_limits=net.audit["limited_spans"],
        documented_directions=net.audit["documented_directions"],
        mirrored_spans=net.audit["mirrored_spans"],
        station_spans=net.audit["block_spans"].get("station", 0),
        estimated_spans=net.audit["block_spans"].get("estimate", 0),
        speed_links=net.audit["speed_links"],
        relief_links=net.audit["relief_links"],
        bend_links=net.audit["bend_links"],
        grade_links=net.audit["grade_links"],
        grade_metres=net.audit["grade_metres"],
    )
    modes = ["fixed", "moving"] + (["sample"] if sample else [])
    if profiles:
        modes.extend(["profile", "profile_moving"] + (["profile_sample"] if sample else []))
    for mode in modes:
        settings = Settings(
            signal="moving" if mode.endswith("moving") else "fixed",
            traffic="sample" if mode.endswith("sample") else "quiet",
            running="profile" if mode.startswith("profile") else "timetable",
        )
        baseline = run(net, settings)
        if mode == "profile":
            for k, t in baseline.trains.items():
                if [(c.station, c.arrival, c.departure) for c in t.calls if c.published] != wanted[
                    k
                ]:
                    raise AssertionError(f"Retiming changed a passenger call on {k}")
                if any(
                    a.station != b.station
                    for a, b in zip(t.calls, net.trains[k].calls, strict=True)
                ):
                    raise AssertionError(f"Retiming changed the route of {k}")
                if any(a.departure >= b.arrival for a, b in pairwise(t.calls)):
                    raise AssertionError(f"Reversed inferred pass times on {k}")
        if settings.signal == "fixed":
            row[mode + "_occupations"] = check_blocks(net, baseline)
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
            if len(events) != len(net.trains[k].calls):
                raise AssertionError(f"Missing event on {day}, trip {k}")
            for i, (a, b) in enumerate(pairwise(events)):
                call = baseline.trains[k].calls[i]
                if a.departure < max(call.departure, a.arrival) or b.arrival <= a.departure:
                    raise AssertionError(f"Invalid event order on {day}, trip {k}")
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
    parser.add_argument(
        "--sample", action="store_true", help="Also test sampled background traffic"
    )
    parser.add_argument("--inventory", type=Path, help="Optional distinct link inventory CSV")
    parser.add_argument(
        "--profiles", action="store_true", help="Repeat checks with the route profile"
    )
    args = parser.parse_args()
    expected = expected_counts(args.data)
    active = expand_calendar(args.data)
    inventory = {} if args.inventory else None
    args.output.parent.mkdir(exist_ok=True, parents=True)
    day = date.fromisoformat(args.start)
    total = 0
    with args.output.open("w", encoding="utf-8", newline="") as f:
        while day <= date.fromisoformat(args.end):
            row = check(
                day, expected, args.data, active[day], args.sample, inventory, args.profiles
            )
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
    if args.inventory:
        args.inventory.parent.mkdir(exist_ok=True, parents=True)
        with args.inventory.open("w", encoding="utf-8", newline="") as f:
            inventory_writer = csv.writer(f, lineterminator="\n")
            inventory_writer.writerow(
                [
                    "a",
                    "b",
                    "from",
                    "to",
                    "lat1",
                    "lon1",
                    "lat2",
                    "lon2",
                    "length",
                    "geometry",
                    "first_day",
                ]
            )
            for identity, first in sorted(inventory.items()):
                inventory_writer.writerow([*identity, first])
    print(f"Verified {total} days. Results in {args.output}")


if __name__ == "__main__":
    main()
