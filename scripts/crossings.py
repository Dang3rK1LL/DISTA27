"""Build the atlas crossing layer from shared OSM nodes and tagged road spans.

Road elevation here is a visual offset above the coarse ground model. Neither
it nor the approach lengths are surveys or inputs to railway operating rules.
"""

import argparse
import csv
from collections import Counter, defaultdict
from heapq import heappop, heappush
from itertools import pairwise
from math import atan2, ceil, floor, hypot
from pathlib import Path

from scripts.atlas_data import MAP, PBF, project, save, source
from scripts.atlas_revisions import corrected

WIDTHS = {
    "motorway": 11,
    "trunk": 10,
    "primary": 9,
    "secondary": 8,
    "tertiary": 7,
    "unclassified": 5,
    "residential": 5,
    "living_street": 4,
    "service": 3,
    "pedestrian": 5,
    "cycleway": 2,
    "footway": 2,
    "path": 1.5,
    "steps": 2,
    "track": 3,
    "corridor": 2,
}
CROSSINGS = {"crossing", "level_crossing", "tram_crossing", "tram_level_crossing"}
ROAD_TAGS = (
    "name",
    "ref",
    "highway",
    "bridge",
    "layer",
    "width",
    "lanes",
    "sidewalk",
    "sidewalk:both",
)
RAIL_TYPES = {"rail", "narrow_gauge"}


def points(way, file):
    pts = [(n.ref, *project(n.lon, n.lat)) for n in way.nodes if n.location.valid()]
    return corrected(file.parents[1], way.id, pts)


def roadway(t):
    return (
        t.get("highway", "").removesuffix("_link") in WIDTHS
        and t.get("area") != "yes"
        and t.get("tunnel") != "yes"
    )


def road_tags(t):
    return {k: t[k] for k in ROAD_TAGS if k in t}


def collect(file):
    """Check all bridge ways, even spans starting outside a scenery tile."""
    import osmium

    from scripts.atlas_scope import installed

    scope = installed()
    rails, bridges, crossings = {}, {}, {}
    reader = (
        osmium.FileProcessor(file)
        .with_locations("sparse_mem_array")
        .with_filter(osmium.filter.KeyFilter("railway", "bridge"))
    )
    for obj in reader:
        t = obj.tags
        kind = t.get("railway", "")
        if obj.is_node():
            if any(k in CROSSINGS for k in kind.split(";")):
                crossings[obj.id] = kind
        elif obj.is_way() and len(obj.nodes) > 1:
            if obj.id in scope and kind in RAIL_TYPES:
                if t.get("tunnel") != "yes":
                    rails[obj.id] = (
                        t.get("layer", ""),
                        t.get("bridge", "no") != "no",
                        points(obj, file),
                    )
            elif t.get("bridge") in (
                "yes",
                "viaduct",
                "footbridge",
                "trestle",
                "covered",
                "cantilever",
                "movable",
            ) and roadway(t):
                bridges[obj.id] = (road_tags(t), points(obj, file))
    return rails, bridges, crossings


def layer(value, default):
    try:
        return int(value)
    except ValueError:
        return default


def overhead(rails, bridges):
    """Only extrude signed bridges over a lower surface rail.

    An overlap with a tram sharing the same deck, or a proposed road,
    cannot establish a second elevated structure.
    """
    from shapely import LineString, STRtree

    def shape(pts):
        return LineString([p[1:] for p in pts])

    keys = list(rails)
    index = STRtree([shape(rails[k][2]) for k in keys])
    decks = {}
    for i, (tag, pts) in bridges.items():
        road = shape(pts)
        if not road.length:
            continue
        hits = []
        for j in index.query(road, predicate="crosses"):
            key = keys[j]
            level, bridge, track = rails[key]
            if layer(tag.get("layer", ""), 1) <= layer(level, int(bridge)):
                continue
            if not set(n for n, *_ in pts).isdisjoint(n for n, *_ in track):
                continue
            hits.append(key)
        if hits:
            decks[i] = sorted(hits)
    return decks


def road_details(file, bridges, decks, crossings):
    """Collect neighbouring roads for approaches and ways sharing crossing nodes."""
    import osmium
    from osmium.osm import WAY

    # Limit the in-memory road graph to the vicinity of actual overpasses.
    cells = set()
    for i in decks:
        for _, x, z in bridges[i][1]:
            for a in range(-1, 2):
                for b in range(-1, 2):
                    cells.add((floor(x / 160) + a, floor(z / 160) + b))
    neighbours = {}
    crossings_by_road = {}
    reader = (
        osmium.FileProcessor(file)
        .with_locations("sparse_mem_array")
        .with_filter(osmium.filter.EntityFilter(WAY))
        .with_filter(osmium.filter.KeyFilter("highway"))
    )
    for obj in reader:
        if len(obj.nodes) < 2 or not roadway(obj.tags):
            continue
        near = False
        for node in (obj.nodes[0], obj.nodes[-1]):
            if node.location.valid():
                x, z = project(node.lon, node.lat)
                if (floor(x / 160), floor(z / 160)) in cells:
                    near = True
        cross = any(node.ref in crossings for node in obj.nodes)
        if not near and not cross and obj.id not in decks:
            continue
        record = (road_tags(obj.tags), points(obj, file))
        if len(record[1]) < 2:
            continue
        if cross:
            crossings_by_road[obj.id] = record
        if near or obj.id in decks:
            neighbours[obj.id] = record
    return neighbours, crossings_by_road


def width(tags):
    """Prefer a simple measured width. Keep other displays class-based."""
    try:
        value = float(tags.get("width", "").removesuffix("m").strip())
        if 0.6 <= value <= 35:
            return round(value, 1)
    except ValueError:
        pass
    return WIDTHS[tags["highway"].removesuffix("_link")]


def ramp_length(tag):
    # These are purely drawing distances. Steps meet the ground much sooner
    # than a road. The actual street bends and forks come from shared IDs.
    kind = tag["highway"].removesuffix("_link")
    if kind == "steps":
        return 14
    if kind in ("footway", "path", "corridor"):
        return 42
    if kind in ("motorway", "trunk", "primary"):
        return 124
    return 85


def approach_distances(roads, decks, level_nodes):
    """One elevation per junction, including side streets at either end.

    Start on each mapped bridge. Walk the adjoining street network up to one
    ramp length and use the shortest distance from any deck. Never cross a
    ground-level railway node or jump to a nearby but unconnected road.
    """
    graph = defaultdict(list)
    cost = {}
    for i, (tag, pts) in roads.items():
        length = ramp_length(tag)
        if i in decks:
            for n, x, z in pts:
                cost[n] = 0.0
        else:
            for (a, x, z), (b, u, v) in pairwise(pts):
                step = hypot(u - x, v - z) / length
                graph[a].append((b, step))
                graph[b].append((a, step))
    queue = []
    for n in cost:
        heappush(queue, (0.0, n))
    while queue:
        d, n = heappop(queue)
        if d > cost[n]:
            continue
        for adj, step in graph[n]:
            if adj not in level_nodes and d + step < cost.get(adj, 1.0):
                cost[adj] = d + step
                heappush(queue, (d + step, adj))
    return cost


def street_sections(tag, pts, cost, deck):
    """Subdivide the ramps, preserving mapped vertices and shared heights."""
    section = []
    length = ramp_length(tag)
    for (a, x, z), (b, u, v) in pairwise(pts):
        x0 = cost.get(a, 1.0)
        x1 = cost.get(b, 1.0)
        size = hypot(u - x, v - z)
        if not size:
            continue
        if min(x0, x1) >= 1:
            if section:
                yield section
            section = []
            continue
        steps = max(1, ceil(size / (12 if deck else 6)))
        for j in range(steps + 1):
            f = j / steps
            d = (
                x0
                if not j
                else x1
                if j == steps
                else min(1.0, x0 + f * size / length, x1 + (1 - f) * size / length)
            )
            # A road with a fixed level crossing still needs a continuous
            # descent if the distance to the tracks is shorter than the ramp.
            if abs(x0 - x1) > size / length + 0.0001:
                d = x0 + (x1 - x0) * f
            h = 1 - d * d * (3 - 2 * d) if not deck else 1.0
            pt = [round((x + (u - x) * f) * 10), round((z + (v - z) * f) * 10), round(1000 * h)]
            if section and section[-1][0:2] == pt[0:2]:
                continue
            if section and not pt[2] and not section[-1][2]:
                if len(section) > 1:
                    yield section
                section = []
            section.append(pt)
    if len(section) > 1:
        yield section


def street_layer(roads, decks, level_nodes):
    cost = approach_distances(roads, decks, level_nodes)
    result = []
    junctions = defaultdict(list)
    for i, (tag, pts) in roads.items():
        if not any(n in cost for n, x, z in pts):
            continue
        for j, (n, x, z) in enumerate(pts):
            if n in cost:
                # Count a through street on both sides of the junction.
                degree = 1 if j in (0, len(pts) - 1) else 2
                junctions[n].extend([(width(tag), x, z)] * degree)
        hit = decks.get(i, [])
        for section in street_sections(tag, pts, cost, bool(hit)):
            if len(section) < 2 or not any(p[2] for p in section):
                continue
            if not hit and max(p[2] for p in section) < 2:
                continue
            walk = tag.get("sidewalk:both") == "yes" or tag.get("sidewalk") in ("both", "yes")
            result.append(
                [
                    i,
                    tag.get("name") or tag.get("ref", ""),
                    tag["highway"],
                    width(tag),
                    walk,
                    hit,
                    [value for pt in section for value in pt],
                ]
            )
    pads = []
    for node, arms in junctions.items():
        if len(arms) < 3:
            continue
        widest, x, z = max(arms)
        d = cost[node]
        pads.append(
            [node, round(x * 10), round(z * 10), widest, round(1000 * (1 - d * d * (3 - 2 * d)))]
        )
    return result, pads


def grade_layer(ground, rails, crossings):
    """Require one shared OSM node on a mapped surface rail and street."""
    tracks = defaultdict(list)
    for i, (_, bridge, pts) in rails.items():
        if not bridge:
            for n, x, z in pts:
                if n in crossings:
                    tracks[n].append(i)
    candidates = {}
    for i, (tag, pts) in ground.items():
        if tag.get("bridge", "no") != "no":
            continue
        w = width(tag)
        for j, (n, x, z) in enumerate(pts):
            if n not in tracks:
                continue
            a, b = pts[max(0, j - 1)], pts[min(j + 1, len(pts) - 1)]
            if a == b:
                continue
            angle = round(atan2(b[2] - a[2], b[1] - a[1]), 4)
            if n not in candidates or w > candidates[n][4]:
                candidates[n] = [
                    n,
                    round(10 * x),
                    round(10 * z),
                    angle,
                    w,
                    i,
                    tracks[n],
                    crossings[n],
                ]
    return list(candidates.values())


def ends(roads, decks):
    """Keep ambiguous and non-street endpoints explicit in the shipped layer."""
    with (MAP / "bridge_ends.csv").open(encoding="utf-8-sig") as src:
        reviewed = {
            (int(r["road_id"]), int(r["node"])): (r["kind"], int(r["way"] or 0))
            for r in csv.DictReader(src)
        }
    degree = Counter(n for tag, pts in roads.values() for n, x, z in pts)
    result = []
    for i in decks:
        pts = roads[i][1]
        for side, (n, x, z) in enumerate((pts[0], pts[-1])):
            if degree[n] != 1:
                continue
            kind, way = reviewed.pop((i, n))
            result.append([i, n, side, kind, way])
    if any(i in decks for i, n in reviewed):
        raise ValueError("Check road endpoints against the saved OSM edition")
    return result


def build(rails, crossings, decks, roads, ground):
    grade = grade_layer(ground, rails, crossings)
    streets, junctions = street_layer(roads, decks, crossings)
    shown = Counter(r[0] for r in streets if r[5])
    if set(shown) != set(decks) or any(n != 1 for n in shown.values()):
        raise ValueError("Missing or split bridge geometry")
    print(
        f"{len(decks)} bridge ways, {len(streets) - len(decks)} adjoining street sections, {len(grade)} level crossings"
    )
    save(
        "crossings.json",
        dict(streets=streets, grade=grade, junctions=junctions, ends=ends(roads, decks)),
    )


def main(folder):
    file = source(folder, PBF)
    rails, bridges, crossings = collect(file)
    decks = overhead(rails, bridges)
    roads, ground = road_details(file, bridges, decks, crossings)
    build(rails, crossings, decks, roads, ground)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path, default=Path("evidence"), nargs="?")
    main(cli.parse_args().folder)
