"""Build the optional OSM display layer from Geofabrik's Hungary PBF.

This preprocessing step never changes a timetable, track reservation or
running time. Run after scripts.coverage --inventory output/inventory.csv.
"""

import argparse
import csv
import json
from collections import Counter, defaultdict
from hashlib import file_digest
from heapq import heappop, heappush, nsmallest
from itertools import pairwise
from math import hypot
from pathlib import Path

from dista.gtfs import DEFAULT_DATA

DESTINATION = DEFAULT_DATA / "cartography" / "tracks.json"


def extract(pbf, scope=None):
    """Read railways only. Discard contributor data and unrelated features."""
    import osmium

    reader = (
        osmium.FileProcessor(pbf)
        .with_locations("sparse_mem_array")
        .with_filter(osmium.filter.KeyFilter("railway"))
    )
    for record in reader:
        kind = record.tags["railway"]
        if record.is_node() and kind in ("station", "halt", "tram_stop", "junction", "stop"):
            name = record.tags.get("name")
            if name:
                yield name, (record.location.lat, record.location.lon)
        if record.is_way() and kind in ("rail", "narrow_gauge", "light_rail", "tram"):
            if scope is not None and record.id not in scope:
                continue
            points = [(n.ref, (n.lat, n.lon)) for n in record.nodes if n.location.valid()]
            yield None, (record.tags.get("service", ""), points)


def distance(a, b):
    # Local projection in metres for visual matching within Hungary.
    return hypot(111100 * (b[0] - a[0]), 75800 * (b[1] - a[1]))


def cell(p):
    return int(100 * p[0]), int(100 * p[1])


class TrackMap:
    def __init__(self, features):
        self.locations = defaultdict(list)
        self.position = {}
        self.adjacent = defaultdict(dict)
        self.main = set()
        self.grid = defaultdict(list)
        for name, value in features:
            if name:
                self.locations[name.casefold()].append(value)
                continue
            service, points = value
            self.position.update(points)
            if not service:
                self.main.update(k for k, _ in points)
            # Routing preference, never an operating speed. Penalize yard
            # shortcuts while allowing crossovers and station approaches.
            weight = 1 if not service else 1.4 if service in ("crossover", "siding") else 3
            for (u, a), (v, b) in pairwise(points):
                self.adjacent[u][v] = self.adjacent[v][u] = distance(a, b) * weight
        for k, point in self.position.items():
            self.grid[cell(point)].append(k)

    def anchor(self, name, reference, extra):
        nearby = self.locations.get(name.casefold(), [])
        if nearby:
            point = min(nearby, key=lambda p: distance(reference, p))
            if distance(reference, point) <= (4000 if extra else 750):
                return point
        return reference

    def candidates(self, point, extra):
        x, y = cell(point)
        radius = 2 if extra else 1
        choices = []
        for i in range(x - radius, x + radius + 1):
            for j in range(y - radius, y + radius + 1):
                for k in self.grid[i, j]:
                    offset = distance(point, self.position[k])
                    if offset <= (1200 if extra else 350):
                        choices.append((offset * 2 + (0 if k in self.main else 65), k))
        return {k: cost for cost, k in nsmallest(14, choices)}

    def route(self, starts, ends, limit):
        """Bounded multi-source Dijkstra between candidate rail vertices."""
        queue, best, previous = [], {}, {}
        for k, cost in starts.items():
            heappush(queue, (cost, k, None))
        target = None
        while queue:
            cost, k, via = heappop(queue)
            if cost > limit:
                break
            if k in best:
                continue
            best[k], previous[k] = cost, via
            if k in ends and cost + ends[k] < limit:
                target, limit = k, cost + ends[k]
            for other, weight in self.adjacent[k].items():
                if other not in best and cost + weight <= limit:
                    heappush(queue, (cost + weight, other, k))
        path = []
        while target is not None:
            path.append(self.position[target])
            target = previous[target]
        return path[::-1]


def simplify(points, tolerance=12):
    """Retain bends with more than 12 m deviation from a straight segment."""
    if len(points) < 3:
        return points
    start, end = points[0], points[-1]
    dx = (end[0] - start[0]) * 111100
    dy = (end[1] - start[1]) * 75800
    total = max(hypot(dx, dy), 0.01)

    def error(i):
        x = (points[i][0] - start[0]) * 111100
        y = (points[i][1] - start[1]) * 75800
        return abs(x * dy - y * dx) / total

    j = max(range(1, len(points) - 1), key=error)
    if error(j) <= tolerance:
        return [start, end]
    return simplify(points[: j + 1], tolerance)[:-1] + simplify(points[j:], tolerance)


def align(inventory, graph, raw=None, *, references=None, exclude=()):
    names, anchors, candidates, links = {}, {}, {}, {}
    for row in inventory:
        a, b = row["a"], row["b"]
        if a in exclude or b in exclude:
            continue
        for k, label, i in [(a, "from", "1"), (b, "to", "2")]:
            if k in names:
                continue
            names[k] = row[label]
            extra = k.startswith("vpe-")
            reference = float(row["lat" + i]), float(row["lon" + i])
            if references and k in references:
                name, _, _, _, lat, lon = references[k]
                if name != names[k]:
                    raise ValueError(f"Check the operational point reference for {k}")
                anchors[k] = (lat, lon)
            else:
                anchors[k] = graph.anchor(names[k], reference, extra)
            candidates[k] = graph.candidates(anchors[k], extra)
        links[a, b] = max(links.get((a, b), 0), int(row["length"]))

    def rounded(p):
        return [round(x, 6) for x in p]

    paths, markers, errors = {}, {}, Counter()
    for (a, b), length in sorted(links.items()):
        path = graph.route(candidates[a], candidates[b], length * 2 + 1200)
        if len(path) < 2:
            errors["no_path"] += 1
            continue
        length_m = sum(distance(x, y) for x, y in pairwise(path))
        if not 0.60 * length <= length_m <= 1.65 * length + 150:
            errors["distance"] += 1
            continue
        # A screen path may be simplified. The optional profile analysis
        # must use the original rail vertices, never this drawing.
        paths[a + "|" + b] = [rounded(p) for p in simplify(path, tolerance=2)]
        if raw is not None:
            snaps = [round(distance(anchors[k], p)) for k, p in ((a, path[0]), (b, path[-1]))]
            raw[a + "|" + b] = dict(points=path, ends=snaps, length=length)
        for k, p in ((a, path[0]), (b, path[-1])):
            if k not in markers or distance(anchors[k], p) < distance(anchors[k], markers[k]):
                markers[k] = rounded(p)
    print(len(paths), "matched links of", len(links), dict(errors), flush=True)
    return dict(paths=paths, markers=markers)


def generate(pbf, inventory, output, raw_output=None, *, atlas=False):
    with pbf.open("rb") as f:
        digest = file_digest(f, "sha256").hexdigest()
    scope, references, exclude = None, {}, ()
    if atlas:
        from scripts.atlas_scope import REFERENCES, STREET_STOPS, installed

        scope, references, exclude = installed(), REFERENCES, STREET_STOPS
    graph = TrackMap(extract(pbf, scope))
    raw = {} if raw_output else None
    with inventory.open(encoding="utf-8-sig", newline="") as f:
        layer = align(csv.DictReader(f), graph, raw, references=references, exclude=exclude)
    if atlas:
        layer.update(streetStops=sorted(exclude), references=references, record="ERA 24899606")
    if raw_output:
        raw_output.parent.mkdir(exist_ok=True, parents=True)
        raw_output.write_text(json.dumps(raw, separators=(",", ":")), encoding="utf-8")
    asset = dict(
        attribution="© OpenStreetMap contributors",
        license="https://opendatacommons.org/licenses/odbl/1-0/",
        source=pbf.name,
        sha256=digest,
        **layer,
    )
    output.parent.mkdir(exist_ok=True, parents=True)
    output.write_text(
        json.dumps(asset, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pbf", type=Path)
    parser.add_argument("--inventory", type=Path, default=Path("output/inventory.csv"))
    parser.add_argument("--output", type=Path, default=DESTINATION)
    parser.add_argument("--raw", type=Path, help="Local full-resolution paths for scripts.terrain")
    parser.add_argument(
        "--atlas", action="store_true", help="Use installed physical tracks for the display drawing"
    )
    args = parser.parse_args()
    generate(args.pbf, args.inventory, args.output, args.raw, atlas=args.atlas)
