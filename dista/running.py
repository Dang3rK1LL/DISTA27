"""Optional running-time margins from the physical route.

Keep passenger stops, topology and scheduled times fixed. The physical
calculation can reduce a late train's opportunity to recover time.
"""

import csv
import json
from collections import defaultdict
from dataclasses import dataclass, replace
from itertools import pairwise
from math import ceil, sqrt


@dataclass(frozen=True)
class Road:
    """Measurements and estimates in increasing link ID order."""

    speed: int = 0
    reference: str = ""
    reported_tracks: int = 0
    interval: str = ""
    rise: float | None = None
    fall: float | None = None
    annex: str = ""
    mapped: int = 0
    heights: tuple = ()
    radii: tuple = ()
    slopes: tuple = ()  # from m, to m, grade in per mille, document page, URL
    rinf_speed: int = 0  # register section maximum in km/h
    line_speed: int = 0  # VPE line maximum, locomotive where values differ
    motor_speed: int = 0  # separate motor coach value if specified
    speed_source: str = ""
    speed_url: str = ""
    era_record: str = ""  # Zenodo edition paired with the section identifier.


def read_rows(path):
    if path.exists():
        with path.open(encoding="utf-8-sig", newline="") as src:
            yield from csv.DictReader(src)


def slope_segments(net, folder):
    """Align grade chainages to the very same entry limits as the signals."""
    groups = defaultdict(list)
    for row in read_rows(folder / "grades.csv"):
        groups[row["from"], row["to"]].append(row)
    if not groups:
        return
    sources = json.loads((folder / "block_sources.json").read_text(encoding="utf-8-sig"))
    limits = {
        (r["from"], r["to"]): int(r["start_m"]) for r in read_rows(folder / "block_limits.csv")
    }
    for span in net.spans:
        ends = net.stations[span.nodes[0]].name, net.stations[span.nodes[-1]].name
        if span.basis != "posts" or ends not in groups or ends not in limits:
            continue
        base = limits[ends] - span.forward[0]
        last = span.forward[0]
        for r in groups[ends]:
            a, b = int(r["start_m"]) - base, int(r["end_m"]) - base
            if not last <= a < b <= span.forward[-1]:
                raise ValueError(f"Unordered or out-of-range grade interval on {ends}")
            last = b
            slope = float(r["per_mille"])
            code, page = r["source"], r["page"]
            ref = f"MÁV {code} · p. {page}"
            url = sources[code]["url"] + "#page=" + page
            for (u, v), (x, y) in zip(pairwise(span.nodes), pairwise(span.distances)):
                left, right = max(x, a), min(y, b)
                if left >= right:
                    continue
                if u < v:
                    yield (u, v), (left - x, right - x, slope, ref, url)
                else:
                    yield (v, u), (y - right, y - left, -slope, ref, url)


def collect(net, folder, ranges=()):
    """Attach evidence only to the same named link on the same line."""
    evidence = {}
    for row in read_rows(folder / "line_evidence.csv"):
        a, b = row["a"], row["b"]
        pair = (a, b) if a < b else (b, a)
        link = net.links.get(pair)
        if (
            not link
            or link.line != row["line"]
            or (net.stations[a].name, net.stations[b].name) != (row["from"], row["to"])
        ):
            continue
        evidence[pair] = row
    speeds = defaultdict(set)
    for pair, row in ranges:
        # A tariff line and the annex may number the same railway differently.
        source = (
            f"VPE 10B 2.3.1 p. {row['pages']} · {row['annex_line']} · {row['from']} – {row['to']}"
        )
        speeds[pair].add((int(row["kmh"]), int(row["motor_kmh"] or 0), source, ""))
    for row in read_rows(folder / "local_speeds.csv"):
        a, b = row["a"], row["b"]
        pair = tuple(sorted((a, b)))
        if pair in net.links and (net.stations[a].name, net.stations[b].name) == (
            row["from"],
            row["to"],
        ):
            speeds[pair].add((int(row["kmh"]), 0, row["source"], row["url"]))
    paths = folder / "cartography" / "profiles.json"
    mapped = json.loads(paths.read_text(encoding="utf-8"))["profiles"] if paths.is_file() else {}
    slopes = defaultdict(list)
    for key, section in slope_segments(net, folder):
        slopes[key].append(section)
    for pair, link in net.links.items():
        row = evidence.get(pair, {})
        profile = mapped.get("|".join(pair), {})
        # An alternative path on another service day may have a different length.
        if profile and abs(profile["metres"] - link.length) > max(300, 0.15 * link.length):
            profile = {}
        up = down = None
        interval = ""
        if row.get("grade_from"):
            up, down = float(row["max_up"]), float(row["max_down"])
            if pair[0] != row["a"]:
                up, down = down, up
            interval = row["grade_from"] + " – " + row["grade_to"]
        rinf = int(row.get("kmh") or 0)
        line, motor, source, url = 0, 0, "", ""
        matches = speeds[pair]
        if len({(line, motor) for line, motor, *_ in matches}) == 1:
            line, motor, _, url = min(matches)
            source = " · ".join(sorted(r[2] for r in matches))
        # GTFS lacks formations. Keep both line values, use the lower
        # applicable ceiling, and retain every source for inspection.
        speed = min((v for v in (rinf, line, motor) if v), default=0)
        net.roads[pair] = Road(
            speed,
            row.get("rinf_id", ""),
            int(row.get("reported_tracks") or 0),
            interval,
            up,
            down,
            row.get("annex", ""),
            profile.get("metres", 0),
            tuple(profile.get("heights", ())),
            tuple(profile.get("radii", ())),
            tuple(sorted(slopes[pair])),
            rinf,
            line,
            motor,
            source,
            url,
            row.get("era_record", ""),
        )
    roads = net.roads.values()
    net.audit.update(
        speed_links=sum(bool(x.speed) for x in roads),
        rinf_links=sum(bool(x.rinf_speed) for x in roads),
        line_speed_links=sum(bool(x.line_speed) for x in roads),
        local_speed_links=sum(bool(x.speed_url) for x in roads),
        split_speed_links=sum(bool(x.motor_speed) for x in roads),
        differing_speeds=sum(
            bool(x.rinf_speed and x.line_speed and x.line_speed != x.rinf_speed) for x in roads
        ),
        peak_links=sum(bool(x.interval) for x in roads),
        relief_links=sum(bool(x.heights) for x in roads),
        bend_links=sum(any(x.radii) for x in roads),
        grade_links=sum(bool(x.slopes) for x in roads),
        grade_metres=sum(b - a for x in roads for a, b, *_ in x.slopes),
    )


def orient(road, reverse):
    """Return all arrays in the train's direction. A climb becomes a descent."""
    if not reverse:
        return road.heights, road.radii, road.rise, road.fall
    return road.heights[::-1], road.radii[::-1], road.fall, road.rise


def pieces(length, road, reverse, top):
    """Small distance steps with one grade and one speed ceiling each."""
    count = max(2, len(road.radii) - 1, ceil(length / 100))
    step = length / count
    cap = min(top, road.speed or top) / 3.6
    for i in range(count):
        j = count - 1 - i if reverse else i
        start, end = step * j, step * (j + 1)
        slope = sum(g * max(0, min(end, b) - max(start, a)) / step for a, b, g, *_ in road.slopes)
        radius = (
            road.radii[int((j + 0.5) * (len(road.radii) - 1) / count + 0.5)] if road.radii else 0
        )
        # The assumed 1.6 m/s² combines cant and uncompensated acceleration.
        speed = min(cap, sqrt(1.6 * radius)) if radius else cap
        yield step, speed, -slope if reverse else slope


def envelope(steps, acceleration, braking):
    """Start and stop at rest. Accelerate forward, then brake backwards."""
    speeds = [0.0]
    for distance, cap, grade in steps:
        v = min(speeds[-1], cap)
        speeds[-1] = v
        gain = acceleration - 9.81 * grade / 1000
        speeds.append(min(cap, sqrt(v * v + 2 * gain * distance)))
    speeds[-1] = 0.0
    for j in reversed(range(len(steps))):
        distance, _, grade = steps[j]
        loss = braking + 9.81 * grade / 1000
        speeds[j] = min(speeds[j], sqrt(speeds[j + 1] ** 2 + 2 * loss * distance))
    return speeds


def stop_to_stop(net, nodes, profile):
    """Keep speed continuous across inferred passes, including changes of line."""
    steps = []
    boundaries = [0]
    for a, b in pairwise(nodes):
        pair = tuple(sorted((a, b)))
        road = net.roads.get(pair, Road())
        steps.extend(pieces(net.links[pair].length, road, a > b, profile.speed))
        boundaries.append(len(steps))
    speeds = envelope(steps, profile.acceleration, profile.deceleration)
    seconds = [2 * d / (speeds[i] + speeds[i + 1]) for i, (d, *_) in enumerate(steps)]
    return [ceil(sum(seconds[i:j])) for i, j in pairwise(boundaries)]


def minimums(net, train, profile):
    """Reuse the same calculation for identical stopping patterns."""
    if train.id in net.minimums:
        return net.minimums[train.id]
    result = []
    origin = 0
    for j, call in enumerate(train.calls[1:], 1):
        if not call.published:
            continue
        nodes = tuple(c.station for c in train.calls[origin : j + 1])
        key = train.profile, nodes
        if key not in net.envelopes:
            net.envelopes[key] = stop_to_stop(net, nodes, profile)
        result.extend(net.envelopes[key])
        origin = j
    net.minimums[train.id] = tuple(result)
    return net.minimums[train.id]


def profile_schedule(net, profiles):
    """Distribute published stop-to-stop time by physical running-time share.

    The feed stays authoritative even if a crude traction or speed assumption
    implies a longer run. Such links cannot recover a delay from this margin.
    """
    if net.profile_trains:
        return net.profile_trains
    trains = {}
    for key, train in net.trains.items():
        floors = minimums(net, train, profiles[train.profile])
        calls = list(train.calls)
        stops = [i for i, c in enumerate(calls) if c.published]
        for i, j in pairwise(stops):
            if j == i + 1:
                continue
            start, end = calls[i].departure, calls[j].arrival
            total = sum(floors[i:j])
            elapsed = 0
            for k in range(i + 1, j):
                elapsed += floors[k - 1]
                when = start + round((end - start) * elapsed / total)
                when = max(calls[k - 1].departure + 1, min(end - (j - k), when))
                calls[k] = replace(calls[k], arrival=when, departure=when)
        trains[key] = replace(train, calls=tuple(calls))
    net.profile_trains = trains
    return trains
