"""Use route order and tariff kilometres where the VPE tables identify a line."""

from collections import defaultdict
from dataclasses import dataclass
from itertools import pairwise

from .gtfs import Station


@dataclass(frozen=True)
class Distance:
    metres: int
    line: str
    source: str


def connect_tram(stations, paths, distances):
    """Tram and heavy rail have distinct GTFS stops at each end of line 135.

    VPE annex 2.2.2-4 gives the two short connectors. Both modes use the
    same middle links, including the single-track span across the Tisza.
    """
    ids = {s.name: k for k, s in stations.items()}
    algyo = ids.get("Algyő")
    for stop, railway, length, line in (
        ("Szeged, Rókus vasútállomás", "Szeged-Rókus", 1310, "131A"),
        ("Hódmezővásárhelyi Népkert vasútállomás", "Hódmezővásárhelyi Népkert", 300, "131"),
    ):
        u, v = ids.get(stop), ids.get(railway)
        if (u, algyo) not in paths or not v:
            continue
        route = (u, v, algyo)
        paths[u, algyo], paths[algyo, u] = route, route[::-1]
        distances[u, v] = distances[v, u] = Distance(length, line, "MÁV/2.2.2-4/1")


def refine(table, paths):
    """Match GTFS endpoints first, then insert non-passenger passing points.

    Return the added points and the source of each distance separately. A
    tariff kilometre is a proxy for track length, never a map coordinate.
    """
    lines = defaultdict(list)
    for row in table.rail_lines:
        k = row["stop_id"]
        if k:
            if k not in table.stations or table.stations[k].name != row["name"]:
                continue
        elif not row["meeting_source"]:
            continue
        lines[row["operator"], row["line"]].append(row)

    routes = defaultdict(set)
    spans = defaultdict(list)
    for records in lines.values():
        anchors = [i for i, r in enumerate(records) if r["stop_id"]]
        ids = [records[i]["stop_id"] for i in anchors]
        for j, b in enumerate(ids):
            for i, a in enumerate(ids[:j]):
                if (a, b) in paths:
                    route = tuple(ids[i : j + 1])
                    routes[a, b].add(route)
                    routes[b, a].add(route[::-1])
        for i, j in pairwise(anchors):
            a, b = records[i]["stop_id"], records[j]["stop_id"]
            spans[a, b].append(records[i : j + 1])
            spans[b, a].append(records[i : j + 1][::-1])

    # A unique named line can connect an express with intermediate stations
    # even when no local train runs the complete route on this particular day.
    for pair, options in routes.items():
        if len(options) == 1:
            candidate = next(iter(options))
            if set(candidate) - set(paths[pair]):
                paths[pair] = candidate

    added, distances, pieces = {}, {}, {}
    for pair, options in spans.items():
        if len(options) != 1:
            continue
        a, b = pair
        rows = options[0]
        marks = [int(x["tariff_m"]) for x in rows]
        span = marks[-1] - marks[0]
        if not span or any((y - x) * span <= 0 for x, y in pairwise(marks)):
            continue
        start, end = table.stations[a], table.stations[b]
        nodes = [a]
        for row, mark in zip(rows[1:-1], marks[1:-1]):
            # Only the position along the line is known. Interpolate the map
            # symbol between its two GTFS anchors. No boarding call is added.
            k = "vpe-" + row["code"]
            part = (mark - marks[0]) / span
            lat = start.lat + part * (end.lat - start.lat)
            lon = start.lon + part * (end.lon - start.lon)
            kind = "no_meet" if row["spacing_hint"] == "junction" else "meet"
            added.setdefault(
                k, Station(row["name"], lat, lon, kind, row["spacing_hint"], row["meeting_source"])
            )
            nodes.append(k)
        nodes.append(b)
        pieces[pair] = nodes
        for i, (u, v) in enumerate(pairwise(nodes)):
            source = rows[i]["tariff_source"]
            if rows[i + 1]["tariff_source"] != source:
                source += "|" + rows[i + 1]["tariff_source"]
            distances[u, v] = Distance(abs(marks[i + 1] - marks[i]), rows[i]["line"], source)

    if table.rail_lines:
        connect_tram(table.stations, paths, distances)
    for pair, path in paths.items():
        expanded = [path[0]]
        for a, b in pairwise(path):
            expanded.extend(pieces.get((a, b), (a, b))[1:])
        if len(set(expanded)) == len(expanded):
            paths[pair] = tuple(expanded)
    return added, distances
