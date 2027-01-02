"""Rebuild visual railway levels from the archived Hungarian OSM extract.

A bridge is a structure, not a change to the longitudinal profile used for
running times. Keep all drawing heights here, outside the operating model.
"""

import argparse
import gzip
import json
from collections import defaultdict
from itertools import pairwise
from math import floor
from pathlib import Path

from scripts.atlas_data import DEST, PBF, save, source
from scripts.crossings import layer, points, road_tags, roadway

# Way 629309379 has a physical superstructure but railway=disused.
# Do not add a track, route, signal relationship or capacity for it.
SHELL = 629309379
DANUBE = {949850402, 1059980559, SHELL}


def bridge(tags):
    return tags.get("bridge", "no") != "no"


def level(tags):
    return layer(tags.get("layer", ""), int(bridge(tags)))


def rounded(pts):
    """Match the decimetre centre lines in rail.json exactly."""
    return [(n, round(10 * x) / 10, round(10 * z) / 10) for n, x, z in pts]


def collect(file):
    import osmium

    from scripts.atlas_scope import installed

    scope = installed()

    def reader(tag):
        return (
            osmium.FileProcessor(file)
            .with_locations("sparse_mem_array")
            .with_filter(osmium.filter.EntityFilter(osmium.osm.WAY))
            .with_filter(osmium.filter.KeyFilter(tag))
        )

    rails, roads, cells = {}, {}, set()
    for way in reader("railway"):
        if way.id not in scope and way.id != SHELL:
            continue
        if len(way.nodes) < 2:
            continue
        pts = rounded(points(way, file))
        rails[way.id] = (dict(way.tags), pts)
        if bridge(way.tags):
            x = [floor(p[1] / 180) for p in pts]
            z = [floor(p[2] / 180) for p in pts]
            for a in range(min(x) - 1, max(x) + 2):
                for b in range(min(z) - 1, max(z) + 2):
                    cells.add((a, b))
    # Collect surface road centre lines near decks to keep indicative piers
    # away from through traffic, including long ways divided across tiles.
    from scripts.atlas_data import project

    at_grade = {row[5] for row in read("crossings")["grade"]}
    for way in reader("highway"):
        if len(way.nodes) < 2 or not roadway(way.tags):
            continue
        for n in way.nodes:
            if n.location.valid():
                x, z = project(n.lon, n.lat)
                if way.id in at_grade or (floor(x / 180), floor(z / 180)) in cells:
                    roads[way.id] = (road_tags(way.tags), points(way, file))
                    break
    return rails, roads


def read(name):
    with gzip.open(DEST / (name + ".json.gz")) as archive:
        return json.load(archive)


def terrain():
    """Same bilinear interpolation as the viewer with relief enabled."""
    from struct import unpack

    from scripts.atlas_data import EAST, LAT, LON, NORTH

    g = read("grid")
    w = g["width"]
    with gzip.open(DEST / "relief.bin.gz") as f:
        grid = unpack(f"<{w * g['height']}H", f.read())

    def height(x, z):
        u = (x / EAST + LON - g["west"]) * g["samples"]
        v = (g["north"] - LAT + z / NORTH) * g["samples"]
        if not (0 <= u < w - 1 and 0 <= v < g["height"] - 1):
            return 0
        i = int(v) * w + int(u)
        a, b = u % 1, v % 1
        top = (grid[i] or 100) * (1 - a) + (grid[i + 1] or 100) * a
        bottom = (grid[i + w] or 100) * (1 - a) + (grid[i + w + 1] or 100) * a
        return top * (1 - b) + bottom * b - 100

    return height


def centre_lines(ways):
    from shapely import LineString

    return {
        i: LineString([p[1:] for p in pts])
        for i, (tag, pts) in ways.items()
        if tag.get("tunnel") != "yes"
    }


def crossings(rails, shapes):
    """Distinguish a vertical crossing from a shared turnout or diamond."""
    from shapely import STRtree

    ids = list(shapes)
    index = STRtree(list(shapes.values()))
    over, uncertain = set(), set()
    for i, shape in shapes.items():
        tags, pts = rails[i]
        nodes = {p[0] for p in pts}
        for j in index.query(shape, predicate="crosses"):
            k = ids[j]
            if k <= i:
                continue
            other, line = rails[k]
            if not nodes.isdisjoint(p[0] for p in line):
                continue
            if bridge(tags) and level(tags) > level(other):
                over.add((i, k))
            elif bridge(other) and level(other) > level(tags):
                over.add((k, i))
            else:
                uncertain.add((i, k))
    return sorted(over), sorted(uncertain)


def roads_under(rails, shapes, roads):
    """Mapped roads and paths below a railway, including at a way split."""
    from shapely import STRtree

    from scripts.crossings import width

    paths = centre_lines(roads)
    ids = list(paths)
    index = STRtree(list(paths.values()))
    under = defaultdict(list)
    for i, shape in shapes.items():
        tag, pts = rails[i]
        if not bridge(tag):
            continue
        nodes = {p[0] for p in pts}
        for j in index.query(shape, predicate="intersects"):
            k = ids[j]
            road, line = roads[k]
            if level(tag) <= level(road) or not nodes.isdisjoint(p[0] for p in line):
                continue
            walk = road["highway"] in {
                "footway",
                "steps",
                "corridor",
                "cycleway",
                "pedestrian",
                "path",
            }
            under[i].append((k, paths[k], width(road), walk))
    return under


def groups(keys, joined):
    """Connected components for ways which share a bridge or abutment."""
    neighbours = defaultdict(set)
    for a, b in joined:
        neighbours[a].add(b)
        neighbours[b].add(a)
    out = {}
    for start in sorted(keys):
        if start in out:
            continue
        stack = [start]
        while stack:
            i = stack.pop()
            if i not in out:
                out[i] = start
                stack.extend(neighbours[i])
    return out


def deck_groups(rails, shapes):
    from shapely import STRtree

    ids = [i for i in shapes if bridge(rails[i][0])]
    tree = STRtree([shapes[i] for i in ids])
    joined = []
    for i in ids:
        t, pts = rails[i]
        nodes = {p[0] for p in pts}
        for j in tree.query(shapes[i], predicate="dwithin", distance=10):
            k = ids[j]
            if k <= i:
                continue
            other, line = rails[k]
            if not nodes.isdisjoint(p[0] for p in line):
                joined.append((i, k))
            elif level(t) == level(other) and shapes[i].hausdorff_distance(shapes[k]) < 12:
                # Close parallel ways share a foundation, not a routing node.
                joined.append((i, k))
    return groups(ids, joined)


def street_lines(data):
    from shapely import LineString

    return {
        i: LineString([(x / 10, z / 10) for x, z in zip(raw[::3], raw[1::3])])
        for i, name, kind, width, walk, below, raw in data["streets"]
        if below
    }


def deck_heights(rails, shapes, decks, roads, over, data, streets, height):
    """Two estimates per deck. Use a constant level across water, with and
    without terrain. A bridge over another deck needs a second clear space.
    """
    from math import ceil

    # Negative keys refer to street *sections*. Several sections can come
    # from one OSM way. Keep adjoining ramps at a common height at junctions.
    joined = list(decks.items())
    road_key = {}
    vertices = {}
    for n, (i, name, _, _, _, below, raw) in enumerate(data["streets"], 1):
        for x, z, h in zip(raw[::3], raw[1::3], raw[2::3]):
            if h:
                joined.append((-n, vertices.setdefault((x, z), -n)))
        if not below:
            continue
        road_key[i] = -n

    keys = set(decks).union(range(-len(data["streets"]), 0))
    group = groups(keys, joined)
    flat, ground = defaultdict(float), {}

    def require(k, shape, clear):
        g = group[k]
        flat[g] = max(flat[g], clear)
        steps = ceil(shape.length / 15)
        samples = [*shape.coords, *(shape.interpolate(m * 15).coords[0] for m in range(1, steps))]
        ground[g] = max(ground.get(g, -100), max(height(*p) for p in samples))

    for k in decks:
        shape = shapes[k]
        # Schematic drawing tiers, in metres. A short culvert should not
        # acquire a flyover's ramp. Roles take precedence over span length.
        clear = 1.2 if shape.length < 14 else 2.2 if shape.length < 45 else 3.8
        if shape.length >= 110:
            clear = 6.2
        if shape.length >= 300:
            clear = 9.6
        if k in DANUBE:
            clear = 11.2
        for _, _, _, pedestrian in roads.get(k, ()):
            clear = max(clear, 3.8 if pedestrian else 6.2)
        require(k, shape, clear)
    # One clear drawing envelope above the wire, including the underside.
    for i, k in road_key.items():
        require(k, streets[i], 8.55)
    for i, k in over:
        flat[group[i]] = max(flat[group[i]], 8.55)
    levels = {g: (round(h * 100), round((h + ground[g]) * 100)) for g, h in flat.items()}
    keys = {i: group[i] for i in decks}
    keys.update({-i: group[k] for i, k in road_key.items()})
    street = [group[-n - 1] for n in range(len(data["streets"]))]
    junction = [group.get(vertices.get((x, z))) for _, x, z, _, _ in data["junctions"]]
    return keys, levels, street, junction


def clearance(rails, shapes, decks, roads, over, data, streets):
    """Reserve underpasses and keep the lower track on its own level."""
    from shapely import Point
    from shapely.ops import nearest_points

    protected = defaultdict(set)
    below = defaultdict(list)
    avoid = defaultdict(list)
    checks = []

    def register(top, lower, span, margin):
        line = shapes[lower]
        intersections = span.intersection(line)
        points = [
            p
            for p in getattr(intersections, "geoms", [intersections])
            if isinstance(p, Point) and not p.is_empty
        ]
        if not points:  # independent rounding of the street and railway
            first, last = nearest_points(span, line)
            if first.distance(last) > 0.35:
                raise ValueError(f"Unmatched crossing {top} / {lower}")
            points = [last]
        for p in points:
            m = line.project(p)
            a = span.project(p)
            checks.append([top, lower, round(a * 100), round(m * 100)])
            if lower not in decks:
                for v in (m - margin, m, m + margin):
                    protected[lower].add(max(0, min(line.length, v)))

    for i, k in over:
        below[i].append(k)
        avoid[i].append((shapes[k], 4.7))
        register(i, k, shapes[i], 6)
    for i, _, _, width, walk, lower, _ in data["streets"]:
        for k in lower:
            register(-i, k, streets[i], width / 2 + (4 if walk else 3))
    for k, values in roads.items():
        for _, shape, w, _ in values:
            avoid[k].append((shape, w / 2 + (1.1 if k in DANUBE else 2)))
    return below, avoid, protected, checks


def bearings(key, shape, avoid):
    """Distances on each deck. Never place piers across a lower route."""
    from math import ceil

    length = shape.length
    if key in DANUBE:
        # Takács 2021 p.8, 49.26 + four 98.52 + 49.26 m.
        positions = [0.1, 0.3, 0.5, 0.7, 0.9]
    else:
        n = max(1, ceil(length / 36))
        positions = [i / n for i in range(1, n)]
    supports = []
    for fraction in [0, *positions, 1]:
        m = length * fraction
        p = shape.interpolate(m)
        if all(p.distance(line) > margin for line, margin in avoid):
            supports.append(round(m * 100))
    return supports


def profile_graph(rails, decks, protected):
    """Split only at map nodes and places where a track has to stay down.

    Use shared OSM IDs, never a nearest-track snap. Negative node IDs mark
    temporary samples on an edge. They cannot join two independent tracks.
    """
    from math import dist

    graph = defaultdict(list)
    paths = {}
    sample = 0
    for i, (tag, pts) in rails.items():
        if tag.get("tunnel") == "yes":
            continue
        if i in decks:
            continue
        stops = sorted(protected.get(i, ()), reverse=True)
        sections = [(0, pts[0][0])]
        at = 0
        for a, b in pairwise(pts):
            end = at + dist(a[1:], b[1:])
            while stops and stops[-1] <= end + 0.02:
                m = stops.pop()
                if at + 0.02 < m < end - 0.02 and m - sections[-1][0] > 0.02:
                    sample -= 1
                    sections.append((m, sample))
            at = end
            sections.append((at, b[0]))
        paths[i] = sections
        for (start, a), (end, b) in pairwise(sections):
            if a == b:
                continue
            d = max(end - start, 0.01)
            graph[a].append((b, d))
            graph[b].append((a, d))
    return graph, paths


def surface_roads(data, roads, edges):
    """Keep local streets in contact with raised level-crossing panels.

    Only explicit grade crossing nodes tie the two drawing networks together.
    Offset other street IDs so proximity never becomes a connection.
    """
    from math import dist

    crossing = {r[0] for r in data["grade"]}

    def key(n):
        return n if n in crossing else n + 10**11

    paths = {}
    for i, (tag, pts) in roads.items():
        if bridge(tag) or tag.get("tunnel") == "yes":
            continue
        path = [(key(n), x, z) for n, x, z in pts]
        paths[i] = path
        for a, b in pairwise(path):
            step = dist(a[1:], b[1:]) * STREET_SLOPE / SLOPE
            edges[a[0]].append((b[0], step))
            edges[b[0]].append((a[0], step))
    return paths


def street_ramps(roads, paths, lifts):
    from math import dist

    from scripts.crossings import width

    result = []
    for i, path in paths.items():
        if not any(n in lifts for n, x, z in path):
            continue
        section = []

        def append(p, pair):
            xy = [round(10 * x) for x in p]
            if not section or section[-4:-2] != xy:
                section.extend([*xy, *pair])

        def finish():
            if len(section) >= 8:
                result.append([i, width(roads[i][0]), section.copy()])
            section.clear()

        for a, b in pairwise(path):
            first, last = lifts.get(a[0], (0, 0)), lifts.get(b[0], (0, 0))
            if not (max(first) or max(last)):
                finish()
                continue
            d = dist(a[1:], b[1:])
            x, y = max(first) / STREET_SLOPE, max(last) / STREET_SLOPE
            if x + y < d - 0.1:

                def at(m):
                    return [u + (v - u) * m / d for u, v in zip(a[1:], b[1:])]

                if x:
                    append(a[1:], first)
                    append(at(x), (0, 0))
                finish()
                if y:
                    append(at(d - y), (0, 0))
                    append(b[1:], last)
            else:
                append(a[1:], first)
                append(b[1:], last)
        finish()
    return result


def solve_levels(rails, paths, edges, groups, targets, checks, shapes, height):
    """Meet three drawing constraints, with or without the terrain layer.

    A deck has one level. A crossing adds space above the lower rail.
    A track loses at most 3.5 cm of added lift per metre on the approach.
    Pass these requirements along connected tracks until none increases.
    Heights and offsets in this function are in centimetres.
    """
    from heapq import heappop, heappush

    # A deck has an absolute height. A surface point has its lift above
    # local ground. A separate key space keeps these out of the OSM graph.
    def key(group):
        return group - 10**12

    extra = defaultdict(list)
    for i, group in groups.items():
        if i < 0:
            continue
        for n, x, z in rails[i][1]:
            ground = round(100 * height(x, z))
            extra[key(group)].append((n, 0, -ground))
            extra[n].append((key(group), 0, ground))

    for top, lower, _, m in checks:
        upper = key(groups[top])
        if lower in groups:
            extra[key(groups[lower])].append((upper, 855, 855))
        else:
            d, n = min(paths[lower], key=lambda p: abs(p[0] - m / 100))
            if abs(d - m / 100) > 0.05:
                raise ValueError(f"Missing level at crossing {top}/{lower}")
            p = shapes[lower].interpolate(d)
            extra[n].append((upper, 855, 855 + round(100 * height(p.x, p.y))))

    def solve(terrain):
        values = {}
        queue = []

        def require(n, h):
            if h <= values.get(n, 0 if n > -(10**11) else -float("inf")) + 0.000001:
                return
            if n > -(10**11) and h > 4000:
                raise ValueError(f"Contradictory bridge order at {n}")
            values[n] = h
            heappush(queue, (-h, n))

        for group, (flat, y) in targets.items():
            require(key(group), y if terrain else flat)
        while queue:
            cost, n = heappop(queue)
            if -cost < values[n]:
                continue
            for b, d in edges.get(n, ()):
                require(b, -cost - SLOPE * d)
            for b, flat, y in extra.get(n, ()):
                require(b, -cost + (y if terrain else flat))
        return values

    flat, raised = solve(False), solve(True)

    def pair(n):
        return round(flat.get(n, 0)), round(raised.get(n, 0))

    return {g: pair(key(g)) for g in targets}, {
        n: pair(n) for n in flat.keys() | raised.keys() if n > -(10**11)
    }


SLOPE = 3.5
STREET_SLOPE = 15


def approaches(paths, lifts):
    """Keep the original centre lines. Insert two zero-lift samples where
    a long segment reaches ground between independent approaches."""
    packed = {}
    for i, path in paths.items():
        if not any(n in lifts for _, n in path):
            continue
        raw = []

        def add(m, pair):
            if len(raw) >= 6 and tuple(raw[-2:]) == tuple(raw[-5:-3]) == pair:
                del raw[-3:]
            if raw and raw[-3] == round(100 * m):
                del raw[-3:]
            raw.extend((round(100 * m), *pair))

        add(0, lifts.get(path[0][1], (0, 0)))
        for (m, a), (end, b) in pairwise(path):
            start = lifts.get(a, (0, 0))
            finish = lifts.get(b, (0, 0))
            x, y = max(start) / SLOPE, max(finish) / SLOPE
            if x + y < end - m - 0.02:
                if x:
                    add(m + x, (0, 0))
                if y:
                    add(end - y, (0, 0))
            add(end, finish)
        if any(raw[1::3]) or any(raw[2::3]):
            packed[i] = raw
    return packed


def build(rails, roads):
    data = read("crossings")
    shapes = centre_lines(rails)
    decks = deck_groups(rails, shapes)
    over, uncertain = crossings(rails, shapes)
    under = roads_under(rails, shapes, roads)
    streets = street_lines(data)
    height = terrain()
    groups, targets, street, junction = deck_heights(
        rails, shapes, decks, under, over, data, streets, height
    )
    below, avoid, protected, checks = clearance(rails, shapes, decks, under, over, data, streets)
    graph, paths = profile_graph(rails, decks, protected)
    rails_on_map = read("rail")
    portals = [p["nodes"] for t in rails_on_map["tunnels"] for p in t["portals"]]
    for nodes in portals:
        for a, b in pairwise(nodes):
            graph[a].append((b, 0))
            graph[b].append((a, 0))
    ground = surface_roads(data, roads, graph)
    solved, lifts = solve_levels(rails, paths, graph, groups, targets, checks, shapes, height)
    levels = {i: solved[groups[i]] for i in decks}
    street = [solved[g] for g in street]
    junction = [solved.get(g, []) for g in junction]
    ramps = approaches(paths, lifts)
    if set(decks) - {SHELL} != {w[0] for w in rails_on_map["ways"] if w[6]}:
        raise ValueError("Check rail layer edition")
    if rails[SHELL][0]["railway"] != "disused":
        raise ValueError("Review local bridge evidence")

    def lifted(ids):
        return {key: lifts[key] for key in ids if max(lifts.get(key, (0, 0))) > 0}

    packed = {}
    for i in sorted(decks):
        tag, pts = rails[i]
        structure = tag.get("bridge:structure", "")
        packed[i] = [
            *levels[i],
            structure,
            below[i],
            sorted(k for k, *_ in under.get(i, ())),
            bearings(i, shapes[i], avoid[i]),
        ]
    print(
        f"{len(packed) - 1} active bridge ways, {len(ramps)} approach ways, {len(checks)} crossings checked",
        flush=True,
    )
    return dict(
        source=PBF,
        estimated=True,
        references={
            "danube": ["references/deli-duna-bridge-takacs-2021.pdf", 8],
            "alignment": ["references/deli-duna-bridge-procurement.pdf", 3],
        },
        danube=sorted(DANUBE),
        shell=[SHELL, [round(v * 10) for n, x, z in rails[SHELL][1] for v in (x, z)]],
        decks=packed,
        ramps=ramps,
        street=street,
        junction=junction,
        signals=lifted(r[0] for r in rails_on_map["signals"]),
        grade=lifted(r[0] for r in data["grade"]),
        portals=lifted(n for nodes in portals for n in nodes),
        aprons=street_ramps(roads, ground, lifts),
        checks=checks,
        unresolved=uncertain,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path, default=Path("evidence"))
    args = parser.parse_args()
    save("bridges.json", build(*collect(source(args.evidence, PBF))))
