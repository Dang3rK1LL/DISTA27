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
    spacing: str = ""
    reference: str = ""


def section_rules(records):
    """Carry the next named point's following rule back across passenger halts.

    The annex gives a station-level hint, not an inventory of signals. Use
    the line-specific row so different routes through a hub stay distinct.
    """
    hint = source = ""
    for row in reversed(records):
        if row["meeting_source"] and row["spacing_hint"] != "junction":
            hint, source = row["spacing_hint"], row["meeting_source"]
        row["rule"], row["reference"] = hint, source


def connect_lines(lines, paths, added, distances):
    """Resolve particular journeys crossing line numbers at non-public points.

    Each tuple describes a route by tariff line and end codes. Only use
    a route if the whole chain is present on the selected day. At junctions
    the two independent kilometre systems meet at exactly the same code.
    """
    routes = (
        (("30", "03152", "03153"), ("32", "03153", "05827")),
        (("40", "05819", "40717"), ("30M", "40717", "03160")),
        (("41", "06288", "06197"), ("40M", "06197", "43463"), ("40", "43463", "07260")),
        (("40E", "05850", "05852"), ("40", "05852", "05868")),
        (("140", "17228", "17210"), ("135", "17210", "18531")),
        (("140", "17228", "17210"), ("136", "17210", "17665")),
    )
    by_line = {number: rows for (_, number), rows in lines.items()}
    for route in routes:
        nodes, legs = [], {}
        for line, first, last in route:
            rows = by_line.get(line, [])
            index = {r["code"]: i for i, r in enumerate(rows)}
            if first not in index or last not in index:
                break
            i, j = index[first], index[last]
            part = rows[min(i, j) : max(i, j) + 1]
            if j < i:
                part = part[::-1]
            ids = [r["stop_id"] or "vpe-" + r["code"] for r in part]
            if any(k.startswith("vpe-") and k not in added for k in ids):
                break
            nodes.extend(ids[1:] if nodes else ids)
            for (u, v), (a, b) in zip(pairwise(ids), pairwise(part)):
                next_row = b if i < j else a
                d = Distance(
                    abs(int(a["tariff_m"]) - int(b["tariff_m"])),
                    line,
                    a["tariff_source"],
                    next_row["rule"],
                    next_row["reference"],
                )
                legs[u, v] = legs[v, u] = d
        else:
            u, v = nodes[0], nodes[-1]
            if (u, v) in paths:
                paths[u, v], paths[v, u] = tuple(nodes), tuple(reversed(nodes))
                for pair, distance in legs.items():
                    distances.setdefault(pair, distance)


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
        lines[row["operator"], row["line"]].append(row.copy())

    # Trains to Nyíregyháza continue from 80 over 80V. The last VPE
    # point is also the first of 80V. Use a continuous distance counter.
    main = lines.get(("MÁV", "80"), [])
    branch = lines.get(("MÁV", "80V"), [])
    if main and len(branch) == 2 and main[-1]["code"] == branch[0]["code"] == "42135":
        mark = int(main[-1]["tariff_m"]) + int(branch[1]["tariff_m"])
        main.append(dict(branch[1], tariff_m=str(mark)))

    routes = defaultdict(set)
    spans = defaultdict(list)
    for records in lines.values():
        section_rules(records)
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
            next_row = rows[i + 1] if span > 0 else rows[i]
            distances[u, v] = Distance(
                abs(marks[i + 1] - marks[i]),
                next_row["line"],
                source,
                next_row["rule"],
                next_row["reference"],
            )

    if table.rail_lines:
        connect_tram(table.stations, paths, distances)
    for pair, path in paths.items():
        expanded = [path[0]]
        for a, b in pairwise(path):
            expanded.extend(pieces.get((a, b), (a, b))[1:])
        if len(set(expanded)) == len(expanded):
            paths[pair] = tuple(expanded)
    connect_lines(lines, paths, added, distances)
    # Lines 30 and 40 have different pairs of tracks through the same
    # GTFS stop at Budafok. Line 40 skips Albertfalva. The feed's direct
    # Kelenföld–Budafok calls are on the Háros side. Local line 30 trains
    # call at Albertfalva, and through line 30 trains continue to Kastélypark.
    if distances.get(("3640", "824")) and distances["3640", "824"].line == "40":
        for pair, route in paths.items():
            if {"3640", "824", "823"} <= set(route) and (
                "239" in route or set(pair) == {"3640", "824"}
            ):
                paths[pair] = tuple(k for k in route if k != "823")
    return added, distances
