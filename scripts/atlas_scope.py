"""Physical railways drawn in the atlas. This never filters GTFS.

Ordinary station tracks often lack an operator in OSM. Keep them if they
share rail nodes with the national network. A nearby urban line or private
siding is not sufficient. The two narrow-gauge services have GTFS calls.
"""

import gzip
import json
from collections import Counter, defaultdict

from scripts.atlas_data import DEST, project

NATIONAL = {"MÁV", "GYSEV"}
# MÁV line 7 (the Gyermekvasút trips in the feed) and Balatonfenyves GV.
# These OSM ways are on the connected components of the published stops.
GAUGE_SEEDS = {844168526: "2002", 91784729: "988"}

# MÁV 20260331.M2ChangeID, stops.txt. These Szeged and Hódmezővásárhely
# stops are on the urban sections of routes 1/1A. Algyő (7259) also has
# only tram-train calls in this feed, but is on the main railway.
STREET_STOPS = frozenset(str(i) for i in range(152451, 152471))

# ERA 24899606, RINF v12. Display matching only. The interpolated
# Szeged yard was on the tram network, Miskolc outside matching range,
# and the place name Pörböly also belongs to an adjacent forest railway.
# Each record identifies the operational point, line and netReference.
REFERENCES = {
    "vpe-17210": ("Szeged-Rendező", "HU5517210", "140", "5af09249b8", 46.230289, 20.125249),
    "vpe-12641": ("Miskolc-Rendező", "HU5512641", "80/1", "c29640dad8", 48.085237, 20.798174),
    "3885": ("Pörböly", "HU5507153", "154", "1fe3fb789a", 46.199009, 18.82837),
}


def select(tracks):
    """Select by operator, then follow unlabelled yard tracks by shared ID."""
    rail_nodes = defaultdict(list)
    include = {}
    for i, (tag, points) in tracks.items():
        kind = tag.get("railway")
        if kind not in {"rail", "narrow_gauge"}:
            continue
        operator = tag.get("operator", "").upper()
        if operator and operator not in NATIONAL:
            continue
        if tag.get("usage") in ("industrial", "military", "leisure") or tag.get("service") in (
            "spur",
            "industrial",
        ):
            continue
        if kind == "rail":
            if tag.get("gauge") in ("1520", "1000") or tag.get("usage") == "tourism":
                continue
            if operator in NATIONAL:
                include[i] = operator
        elif i in GAUGE_SEEDS:
            include[i] = "GTFS " + GAUGE_SEEDS[i]
        for n, *_ in points:
            rail_nodes[kind, n].append(i)
    stack = list(include)
    while stack:
        i = stack.pop()
        tag, pts = tracks[i]
        kind = tag["railway"]
        for n, *_ in pts:
            for j in rail_nodes.pop((kind, n), ()):
                if j not in include:
                    include[j] = "connected " + kind
                    stack.append(j)
    return include


def read_scope(file):
    import osmium

    candidate = {}
    reader = (
        osmium.FileProcessor(file)
        .with_filter(osmium.filter.EntityFilter(osmium.osm.WAY))
        .with_filter(osmium.filter.KeyFilter("railway"))
    )
    for obj in reader:
        if obj.tags["railway"] in {"rail", "narrow_gauge"} and len(obj.nodes) > 1:
            candidate[obj.id] = (dict(obj.tags), [(n.ref,) for n in obj.nodes])
    scope = select(candidate)
    print("Physical railway scope:", Counter(scope.values()), flush=True)
    return scope


def installed():
    with gzip.open(DEST / "rail.json.gz") as f:
        return {r[0] for r in json.load(f)["ways"]}


def railway_furniture(ways, tables, platforms, signals, headings, connections):
    """Remove orphan urban equipment when the lines beneath it are removed."""
    from shapely import LineString, Point, STRtree

    def shape(raw):
        return LineString([(x / 10, z / 10) for x, z in zip(raw[::2], raw[1::2])])

    index = STRtree([shape(w[9]) for w in ways if not w[7]])

    def close(geom, margin):
        return bool(len(index.query(geom, predicate="dwithin", distance=margin)))

    tables = [t for t in tables if close(shape(t[2]), 2)]
    remaining = {t[0] for t in tables}
    for node, items in connections.items():
        connections[node] = [
            [category, i]
            for category, i in items
            if category not in ("turntable", "traverser") or i in remaining
        ]
    platforms = [t for t in platforms if close(shape(t[2]), 13)]
    # For signals a shared railway node is much stronger evidence than
    # proximity. Tagged stand-alone signs need a retained track beside them.
    signals = {
        n: r for n, r in signals.items() if n in headings or close(Point(project(r[1], r[2])), 3.5)
    }
    return tables, platforms, signals
