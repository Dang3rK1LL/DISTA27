"""Build a single service day without coercing identifiers to numbers."""

import csv
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from .signals import surveys

DEFAULT_DATA = Path(__file__).resolve().parents[1] / "data"
DEFAULT_DAY = "2026-04-15"
WEEK = "monday tuesday wednesday thursday friday saturday sunday".split()


@dataclass(frozen=True, slots=True)
class Station:
    name: str
    lat: float
    lon: float
    meeting: str = "unknown"
    spacing: str = ""
    source: str = ""


@dataclass(frozen=True, slots=True)
class Call:
    station: str
    arrival: int
    departure: int
    published: bool = True
    # Published passenger information for the atlas. These flags never
    # decide whether a train runs or how long it has to dwell.
    pickup: int = 0
    drop_off: int = 0
    sequence: int | None = None


@dataclass(frozen=True, slots=True)
class Train:
    id: str
    name: str
    operator: str
    profile: str
    shape: str
    calls: tuple[Call, ...]


@dataclass
class Timetable:
    day: str
    version: str
    stations: dict[str, Station]
    trains: dict[str, Train]
    shapes: dict[str, list[tuple[float, float]]]
    audit: dict
    rail_lines: tuple[dict, ...] = ()
    block_posts: dict = field(default_factory=dict)
    folder: Path | None = None


def rows(folder, name):
    with (folder / f"{name}.txt").open(encoding="utf-8-sig", newline="") as f:
        yield from csv.DictReader(f)


def seconds(value):
    h, m, s = map(int, value.split(":"))
    if h < 0 or not 0 <= m < 60 or not 0 <= s < 60:
        raise ValueError(f"Bad GTFS time {value!r}")
    return h * 3600 + m * 60 + s


def services(folder, day):
    stamp = day.strftime("%Y%m%d")
    weekday = WEEK[day.weekday()]
    active = set()
    if (folder / "calendar.txt").exists():
        for r in rows(folder, "calendar"):
            if r["start_date"] <= stamp <= r["end_date"] and r[weekday] == "1":
                active.add(r["service_id"])
    if (folder / "calendar_dates.txt").exists():
        for r in rows(folder, "calendar_dates"):
            if r["date"] == stamp:
                if r["exception_type"] == "1":
                    active.add(r["service_id"])
                elif r["exception_type"] == "2":
                    active.discard(r["service_id"])
                else:
                    raise ValueError("Invalid calendar exception")
    return active


def describe(route, trip):
    short = route["route_short_name"].strip()
    long = route["route_long_name"].strip()
    name = " ".join(filter(None, (short, long))) or trip.get("trip_short_name") or trip["trip_id"]
    kind = name.split()[0].upper()
    if kind in {"IC", "EC", "EN", "RJ", "RJX", "ICE", "NJ"}:
        profile = "intercity"
    elif short in ("1", "1A") and route.get("agency_id") == "198":
        profile = "tram-train"
    elif short.startswith(("S", "Z", "G")) and short[1:].isdigit():
        profile = "suburban"
    else:
        profile = "regional"
    return name, profile


def shape_points(folder, wanted):
    if not (folder / "shapes.txt").exists():
        return {}
    raw = defaultdict(list)
    # This file is large. Parse coordinates only for the day's exact shape IDs.
    with (folder / "shapes.txt").open(encoding="utf-8-sig", newline="") as f:
        lines = csv.reader(f)
        header = next(lines)
        si, lat, lon, seq = map(
            header.index, ("shape_id", "shape_pt_lat", "shape_pt_lon", "shape_pt_sequence")
        )
        for r in lines:
            if r and r[si] in wanted:
                raw[r[si]].append((int(r[seq]), float(r[lat]), float(r[lon])))
    return {k: [(a, b) for _, a, b in sorted(v)] for k, v in raw.items()}


def station_table(folder):
    points = {}
    path = folder / "operating_points.csv"
    if path.exists():
        with path.open(encoding="utf-8-sig", newline="") as f:
            for r in csv.DictReader(f):
                points[r["stop_id"], r["name"]] = (
                    r["meeting"],
                    r["spacing_hint"],
                    r["source_pages"],
                )
    result = {}
    for r in rows(folder, "stops"):
        if r["stop_lat"] and r["stop_lon"]:
            k, name = r["stop_id"], r["stop_name"].strip()
            result[k] = Station(
                name, float(r["stop_lat"]), float(r["stop_lon"]), *points.get((k, name), ())
            )
    return result


def load(day=DEFAULT_DAY, folder=DEFAULT_DATA):
    """Read the fixed-time rail subset of a MÁV GTFS directory."""
    folder = Path(folder)
    day = date.fromisoformat(day)
    active = services(folder, day)
    if not active:
        raise ValueError(f"No scheduled service on {day}. Check the feed calendar.")
    info = next(rows(folder, "feed_info"), {}) if (folder / "feed_info.txt").exists() else {}
    agencies = {r.get("agency_id", ""): r["agency_name"] for r in rows(folder, "agency")}
    stops = station_table(folder)
    routes = {r["route_id"]: r for r in rows(folder, "routes")}
    trips = {}
    excluded = Counter()
    for r in rows(folder, "trips"):
        if r["service_id"] not in active:
            continue
        route = routes[r["route_id"]]
        if route["route_type"] != "2":
            excluded["non_rail"] += 1
        elif r["trip_id"] in trips:
            raise ValueError(f"Duplicate trip ID {r['trip_id']}")
        else:
            trips[r["trip_id"]] = r

    calls = defaultdict(list)
    with (folder / "stop_times.txt").open(encoding="utf-8-sig", newline="") as f:
        lines = csv.reader(f)
        header = next(lines)
        tid, arr, dep, stop, seq = map(
            header.index, ("trip_id", "arrival_time", "departure_time", "stop_id", "stop_sequence")
        )
        pickup = header.index("pickup_type") if "pickup_type" in header else None
        drop = header.index("drop_off_type") if "drop_off_type" in header else None
        for r in lines:
            if r and r[tid] in trips:
                sequence = int(r[seq])
                call = Call(
                    r[stop],
                    seconds(r[arr]),
                    seconds(r[dep]),
                    pickup=int(r[pickup] or 0) if pickup is not None else 0,
                    drop_off=int(r[drop] or 0) if drop is not None else 0,
                    sequence=sequence,
                )
                calls[r[tid]].append((sequence, call))

    trains = {}
    isolated = Counter()
    for key in sorted(trips):
        trip = trips[key]
        route = routes[trip["route_id"]]
        events = sorted(calls[key], key=lambda pair: pair[0])
        if len(events) < 2:
            excluded["fewer_than_two_calls"] += 1
            if events:
                isolated[stops[events[0][1].station].name] += 1
            continue
        prev, last_seq = None, -1
        for seq, event in events:
            if event.station not in stops or event.arrival > event.departure or seq <= last_seq:
                raise ValueError(f"Invalid call on {key} at sequence {seq}")
            if prev and (prev.departure >= event.arrival or prev.station == event.station):
                raise ValueError(f"Invalid leg on {key} ending at sequence {seq}")
            last_seq, prev = seq, event
        name, profile = describe(route, trip)
        operator = agencies.get(route.get("agency_id", ""), "Unknown")
        if operator == "Gyermekvasút":
            profile = "heritage"
        trains[key] = Train(
            key, name, operator, profile, trip.get("shape_id", ""), tuple(c for _, c in events)
        )
    if not trains:
        raise ValueError(f"No usable passenger trains on {day}")
    used = {c.station for t in trains.values() for c in t.calls}
    shapes = shape_points(folder, {t.shape for t in trains.values() if t.shape})
    audit = dict(
        excluded=dict(excluded),
        one_call=dict(isolated),
        trains=len(trains),
        stations=len(used),
        meeting=dict(Counter(stops[k].meeting for k in sorted(used))),
        calls=sum(len(t.calls) for t in trains.values()),
        profiles=dict(Counter(t.profile for t in trains.values())),
        operators=dict(Counter(t.operator for t in trains.values())),
        without_shape=sum(t.shape not in shapes for t in trains.values()),
        after_midnight=sum(t.calls[-1].arrival >= 86400 for t in trains.values()),
    )
    lines = folder / "rail_lines.csv"
    records = ()
    if lines.exists():
        with lines.open(encoding="utf-8-sig", newline="") as f:
            records = tuple(csv.DictReader(f))
    return Timetable(
        day.isoformat(),
        info.get("feed_version", "unspecified"),
        {k: stops[k] for k in sorted(used)},
        trains,
        shapes,
        audit,
        records,
        surveys(folder),
        folder,
    )
