"""Infer a common graph from a day's published stopping patterns."""

import csv
import heapq
import math
from collections import Counter, defaultdict
from dataclasses import dataclass, field, replace
from itertools import pairwise

from .alignment import refine
from .gtfs import Call, Station, Timetable, Train
from .running import Road, collect
from .signals import Span, make_spans
from .stations import Signal, station_limits


def edge(a, b):
    return (a, b) if a < b else (b, a)


def metres(p, q):
    """Great-circle distance between two (latitude, longitude) points."""
    a, b = map(math.radians, p)
    c, d = map(math.radians, q)
    h = math.sin((c - a) / 2) ** 2 + math.cos(a) * math.cos(c) * math.sin((d - b) / 2) ** 2
    return 12_742_000 * math.asin(math.sqrt(min(1, h)))


def shortest(graph, start, end, limit=math.inf):
    """Bounded Dijkstra search on links already evidenced by other services."""
    queue = [(0, start, (start,))]
    seen = set()
    while queue:
        cost, here, path = heapq.heappop(queue)
        if here == end:
            return path
        if here in seen:
            continue
        seen.add(here)
        for nxt, distance in graph.get(here, {}).items():
            if nxt not in seen and cost + distance <= limit:
                heapq.heappush(queue, (cost + distance, nxt, path + (nxt,)))
    return ()


@dataclass
class Link:
    length: int
    geometry: list[tuple[float, float]]
    evidence: str = "chord"
    tracks: int = 1
    basis: str = "assumed"
    section: int = 0  # links locked to one direction between passing points
    following: bool = False
    line: str = ""
    tariff_source: str = ""
    spacing: str = ""
    spacing_source: str = ""
    documented_tracks: int = 0
    track_source: str = ""


@dataclass
class Network:
    day: str
    version: str
    stations: dict[str, Station]
    trains: dict[str, Train]
    links: dict[tuple[str, str], Link]
    audit: dict
    spans: tuple[Span, ...] = ()
    plans: dict = field(default_factory=dict, repr=False)
    roads: dict[tuple[str, str], Road] = field(default_factory=dict, repr=False)
    envelopes: dict = field(default_factory=dict, repr=False)
    minimums: dict = field(default_factory=dict, repr=False)
    profile_trains: dict = field(default_factory=dict, repr=False)
    signals: dict[str, list[Signal]] = field(default_factory=dict, repr=False)
    signal_sources: dict = field(default_factory=dict, repr=False)


def infer_paths(table, positions):
    """Split longer non-stop legs over plausible chains of shorter observed legs."""
    pairs = {
        edge(a.station, b.station) for t in table.trains.values() for a, b in pairwise(t.calls)
    }
    distances = {p: max(1, round(metres(positions[p[0]], positions[p[1]]))) for p in pairs}
    graph = defaultdict(dict)
    paths = {}
    for a, b in sorted(pairs, key=lambda p: (distances[p], p)):
        d = distances[a, b]
        # Line 80a curves around the hills via Pécel and Isaszeg. A straight
        # Keleti–Gödöllő shortcut would split fast trains from the S80.
        pair = {table.stations[a].name, table.stations[b].name}
        factor = 1.65 if pair == {"Budapest-Keleti", "Gödöllő"} else 1.35
        path = shortest(graph, a, b, d * factor + 350)
        if not path:
            graph[a][b] = graph[b][a] = d
            path = (a, b)
        paths[a, b] = path
        paths[b, a] = path[::-1]
    # Line 40a has a separate alignment around Ercsi. Represent non-stop
    # services by a separate link up to the Iváncsa proxy for the merge.
    bypass = {"Dunai Finomító", "Ercsi"}
    for pair, path in paths.items():
        names = {table.stations[k].name for k in path}
        if {"Százhalombatta", "Iváncsa", *bypass} <= names:
            paths[pair] = tuple(k for k in path if table.stations[k].name not in bypass)
    return paths


def trace(train, shape, positions, paths, candidates):
    """Reuse only well-anchored shape fragments. Many MÁV shapes are partial."""
    prev = -1
    for a, b in pairwise(train.calls):
        for u, v in pairwise(paths[a.station, b.station]):
            # Ignore distant shape points and restarts, especially on circular trips.
            if prev < 0:
                prev = nearest(shape, positions[u], 0)
            end = nearest(shape, positions[v], prev + 1)
            if prev >= 0 and end > prev + 1:
                pts = [positions[u], *shape[prev + 1 : end], positions[v]]
                length = sum(metres(x, y) for x, y in pairwise(pts))
                if length <= 1.6 * metres(pts[0], pts[-1]) + 100:
                    key = edge(u, v)
                    geometry = pts if u < v else pts[::-1]
                    candidates[key].append((round(length), geometry))
            prev = end


def nearest(shape, point, start):
    distance, idx = 650**2, -1
    for i in range(start, len(shape)):
        lat, lon = shape[i]
        d = ((lat - point[0]) * 111000) ** 2 + ((lon - point[1]) * 76000) ** 2
        if d < distance:
            distance, idx = d, i
    return idx


def geometry(table, positions, paths):
    candidates = defaultdict(list)
    seen = set()
    for train in table.trains.values():
        shape = table.shapes.get(train.shape)
        if shape:
            key = tuple(shape), tuple(c.station for c in train.calls)
            if key not in seen:
                trace(train, shape, positions, paths, candidates)
                seen.add(key)
    links = {}
    for path in paths.values():
        for u, v in pairwise(path):
            if (u, v) in links or u > v:
                continue
            if (u, v) in candidates:
                options = sorted(candidates[u, v])
                length, points = options[len(options) // 2]
                links[u, v] = Link(max(1, length), points, "shape")
            else:
                points = [positions[u], positions[v]]
                links[u, v] = Link(max(1, round(metres(*points))), points)
    return links


def expand(train, paths, links):
    events = [train.calls[0]]
    published = {c.station for c in train.calls}
    for a, b in pairwise(train.calls):
        path = paths[a.station, b.station]
        duration = b.arrival - a.departure
        if len(path) > 2 and (published.intersection(path[1:-1]) or duration < len(path) - 1):
            # A shortcut via another published stop can create a fictitious reversal.
            path = (a.station, b.station)
        if len(path) > 2:
            lengths = [links[edge(u, v)].length for u, v in pairwise(path)]
            total = sum(lengths)
            travelled = 0
            for i, station in enumerate(path[1:-1]):
                travelled += lengths[i]
                when = a.departure + round(duration * travelled / total)
                when = min(b.arrival - (len(lengths) - i - 1), max(events[-1].departure + 1, when))
                events.append(Call(station, when, when, False))
        events.append(b)
    return replace(train, calls=tuple(events))


def build(table: Timetable):
    pos = {k: (s.lat, s.lon) for k, s in table.stations.items()}
    paths = infer_paths(table, pos)
    added, distances = refine(table, paths)
    pos.update({k: (s.lat, s.lon) for k, s in added.items()})
    links = geometry(table, pos, paths)
    for (u, v), link in links.items():
        record = distances.get((u, v))
        if record:
            link.line = record.line
            link.spacing, link.spacing_source = record.spacing, record.reference
            chord = metres(pos[u], pos[v])
            # Tariff and physical kilometres can differ. Reject inconsistent
            # marks and retain the independent geometric fallback.
            if record.source == "MÁV/2.2.2-4/1" or chord <= record.metres <= 2.5 * chord + 300:
                link.length = record.metres
                link.tariff_source = record.source
    trains = {k: expand(t, paths, links) for k, t in table.trains.items()}
    used = Counter(
        edge(a.station, b.station) for t in trains.values() for a, b in pairwise(t.calls)
    )
    for u, v in sorted(used):
        if (u, v) not in links:
            points = [pos[u], pos[v]]
            links[u, v] = Link(max(1, round(metres(*points))), points, "direct")
    links = {k: links[k] for k in sorted(used)}
    audit = {
        **table.audit,
        "links": len(links),
        "geometry": dict(Counter(x.evidence for x in links.values())),
        "passes": sum(len(t.calls) for t in trains.values()) - table.audit["calls"],
    }
    points = {k: s for k, s in added.items() if any(k in pair for pair in links)}
    audit.update(
        extra_points=len(points), tariff_links=sum(bool(x.tariff_source) for x in links.values())
    )
    network = Network(table.day, table.version, {**table.stations, **points}, trains, links, audit)
    assign_tracks(network, table)
    passing_sections(network)
    sources = station_limits(network, table.folder) if table.folder else {}
    for pair, record in table.block_posts.items():
        sources.pop(pair[::-1], None)
        sources[pair] = record
    network.spans = make_spans(network, sources)
    if table.folder:
        collect(network, table.folder, match_ranges(network, table, "line_speeds.csv"))
    return network


# Main corridors with separate directions, interpreted from MÁV's 2026-01-26
# diagram. Waypoints constrain the graph search. These are modelling choices,
# not an inventory of actual track counts or individual line installations.
TRUNKS = (
    "Rákosrendező|Angyalföld",
    # MÁV line 2 station plans, sheets 5–7. The single Danube bridge
    # lies between the paired platforms at Újpest and Aquincum.
    "Angyalföld|Újpest",
    "Aquincum|Óbuda",
    "Őrhegy A elágazás|Őrhegy B elágazás",
    # VPE 2.3.1, p.9. Only these two parts of line 135 have two tracks.
    "Szeged-Rókus|Baktó elágazás",
    "Sártó elágazás|Kopáncs",
    # Szeged city tram tracks (feasibility study, p.112).
    "Szeged, Bécsi körút|Szeged, Anna-kút|Szeged, Pulz utca|Szeged, Rókus vasútállomás",
    "Rákos|Újpalota|Angyalföld",
    "Boba|Celldömölk",
    "Porpác|Szombathely",
    "Siófok|Zamárdi felső",
    "Hatvan|Selyp",
    "Debrecen|Tócóvölgy",
    "Budapest-Déli|Budapest-Kelenföld|Budaörs|Tatabánya|Győr|Hegyeshalom",
    "Budapest-Keleti|Ferencváros|Budapest-Kelenföld",
    "Ferencváros|Kőbánya-Kispest",
    "Budapest-Kelenföld|Albertfalva|Budafok|Kastélypark|Érd alsó|Tárnok|Székesfehérvár|Szabadbattyán",
    "Budafok|Háros|Érd felső|Érd|Százhalombatta|Iváncsa|Pusztaszabolcs",
    "Százhalombatta|Dunai Finomító|Ercsi|Iváncsa",
    "Budapest-Nyugati|Rákosrendező|Rákospalota-Újpest|Göd|Vác|Szob",
    "Óbuda|Pilisvörösvár",
    "Budapest-Keleti|Kőbánya felső|Rákos|Pécel|Gödöllő|Hatvan|Füzesabony|Miskolc-Tiszai|Szerencs",
    "Rákos|Sülysáp|Újszász|Szolnok|Szajol|Mezőtúr|Békéscsaba|Lőkösháza",
    "Budapest-Nyugati|Zugló|Kőbánya-Kispest|Monor|Cegléd|Szolnok",
    "Szajol|Püspökladány|Debrecen|Nyíregyháza",
    "Városföld|Kiskunfélegyháza",
)


def match_ranges(network, table, filename):
    """Match both ends of a link inside one published interval on one line."""
    if not table.folder or not (table.folder / filename).is_file():
        return
    lines = defaultdict(list)
    for row in table.rail_lines:
        lines[row["line"]].append(row)
    with (table.folder / filename).open(encoding="utf-8-sig", newline="") as src:
        for r in csv.DictReader(src):
            if r.get("valid_from") and network.day < r["valid_from"]:
                continue
            if r.get("valid_until") and network.day >= r["valid_until"]:
                continue
            route = lines[r["line"]]
            names = [v["name"] for v in route]
            if names.count(r["from"]) != 1 or names.count(r["to"]) != 1:
                continue
            start, end = names.index(r["from"]), names.index(r["to"])
            if start >= end:
                raise ValueError(f"Reversed or empty range in {filename}: {r}")
            active = [
                v
                for v in route[start : end + 1]
                if not v["stop_id"] or v["stop_id"] in network.stations
            ]
            for a, b in pairwise(active):
                u, v = (c["stop_id"] or "vpe-" + c["code"] for c in (a, b))
                key = edge(u, v)
                link = network.links.get(key)
                if not link or (link.line and link.line != r["line"]):
                    continue
                if network.stations[u].name != a["name"] or network.stations[v].name != b["name"]:
                    continue
                yield key, r


def registered_tracks(network, table):
    """Apply counts only when the matching records agree."""
    candidates = defaultdict(set)
    for key, r in match_ranges(network, table, "track_counts.csv"):
        if r["tracks"] not in ("1", "2", "3") or not r["source"]:
            raise ValueError(f"Invalid track register row {r}")
        candidates[key].add((int(r["tracks"]), r["source"]))
    for key, records in candidates.items():
        if len({count for count, _ in records}) != 1:
            continue
        link = network.links[key]
        link.documented_tracks = next(iter(records))[0]
        link.track_source = " · ".join(sorted(source for _, source in records))
        # Two directions are modelled even on the three-track Keleti approach.
        link.tracks, link.basis = min(2, link.documented_tracks), "register"


def assign_tracks(network, table=None):
    """Use the track register before falling back to diagram and timetable hints."""
    graph = defaultdict(dict)
    ids = {s.name: k for k, s in network.stations.items()}
    for (u, v), link in network.links.items():
        graph[u][v] = graph[v][u] = link.length
    for trunk in TRUNKS:
        for a, b in pairwise(trunk.split("|")):
            if a not in ids or b not in ids:
                continue
            u, v = ids[a], ids[b]
            start, end = network.stations[u], network.stations[v]
            limit = metres((start.lat, start.lon), (end.lat, end.lon)) * 1.8 + 500
            for x, y in pairwise(shortest(graph, u, v, limit)):
                link = network.links[edge(x, y)]
                link.tracks, link.basis = 2, "trunk"
    # The shorter line 30 path would win a search between the same two
    # stops. The direct link is line 40, also double track.
    for (u, v), link in network.links.items():
        if link.line == "40" and {u, v} == {"3640", "824"}:
            link.tracks, link.basis = 2, "trunk"

    if table is not None:
        registered_tracks(network, table)

    # Repeated opposing occupancy can also mean an unobserved passing loop.
    # For such links relax the constraint, but label the inference separately.
    occupancy = defaultdict(list)
    for train in network.trains.values():
        for a, b in pairwise(train.calls):
            key = edge(a.station, b.station)
            if network.links[key].tracks == 1 and not network.links[key].documented_tracks:
                occupancy[key].append((a.departure, b.arrival, a.station))
    for key, entries in occupancy.items():
        overlap = sum(
            x != y and end - start > 60 for (_, end, x), (start, _, y) in pairwise(sorted(entries))
        )
        # A known single track takes precedence over timetable inference.
        if overlap >= 2 and network.links[key].line not in {"2", "30M", "32", "135"}:
            link = network.links[key]
            link.tracks, link.basis = 2, "overlap"
    network.audit["capacity"] = dict(Counter(x.basis for x in network.links.values()))


def passing_sections(net):
    """Join single-track links through confirmed non-meeting points.

    Terminals, junctions and unclassified locations stay independent. A halt
    may be a boundary for some models, but cannot host an opposing meet here.
    """
    touching = defaultdict(list)
    for key in net.links:
        for node in key:
            touching[node].append(key)
    boundaries = {c.station for t in net.trains.values() for c in (t.calls[0], t.calls[-1])}
    through = {
        k
        for k, keys in touching.items()
        if k not in boundaries
        and len(keys) == 2
        and net.stations[k].meeting in {"halt", "no_meet"}
        and all(net.links[e].tracks == 1 for e in keys)
    }
    for train in net.trains.values():
        for a, b, c in zip(train.calls, train.calls[1:], train.calls[2:]):
            if a.station == c.station:
                through.discard(b.station)

    seen = set()
    count = 0
    for key, link in net.links.items():
        if link.tracks > 1 or key in seen:
            continue
        # Connected links within one section share a single reservation.
        group = set()
        todo = [key]
        while todo:
            part = todo.pop()
            if part in group:
                continue
            group.add(part)
            for node in part:
                if node in through:
                    todo.extend(touching[node])
        seen.update(group)
        ends = {k for pair in group for k in pair if k not in through}
        station_spacing = len(ends) == 2 and all(net.stations[k].spacing == "station" for k in ends)
        if len(group) > 1 or station_spacing:
            count += 1
            for pair in group:
                net.links[pair].section = count
    # A multi-link section may admit successive trains in one direction.
    # Look for repeated timetable evidence instead of automatically treating
    # every intermediate passenger halt as a signal or a crossing point.
    windows = defaultdict(list)
    for t in net.trains.values():
        start = 0
        previous = 0
        for i, (a, b) in enumerate(pairwise(t.calls)):
            section = net.links[edge(a.station, b.station)].section
            if section != previous:
                if previous:
                    windows[previous, t.calls[start].station].append(
                        (t.calls[start].departure, a.arrival)
                    )
                start, previous = i, section
        if previous:
            windows[previous, t.calls[start].station].append(
                (t.calls[start].departure, t.calls[-1].arrival)
            )
    following = {
        section
        for (section, _), runs in windows.items()
        if sum(end - start > 60 for (_, end), (start, _) in pairwise(sorted(runs))) >= 2
    }
    # Where the line's scheme is known, the chosen block plan regulates
    # following. The section lock still applies to every opposing movement.
    following.update(x.section for x in net.links.values() if x.section and x.spacing)
    for link in net.links.values():
        link.following = link.section in following
    net.audit.update(
        single_sections=count, following_sections=len(following), through_halts=len(through)
    )
