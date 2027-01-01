"""Make small, separate OSM scenery layers for the 3D atlas.

Use real outlines and streets for orientation. Buildings and trees are context
only. No land-use or scenery data is fed back to the railway model.
"""

import argparse
import gzip
import json
from collections import Counter, defaultdict
from itertools import pairwise
from math import ceil, floor, hypot
from pathlib import Path

from scripts.atlas_data import DEST, MAP, PBF, project, save, source
from scripts.crossings import WIDTHS, width

# Ground cover at roughly 75 m spacing, plus detailed station surroundings.
WEST, NORTH, RES = -270000, -165000, 75
SIZE = 7200, 4400
PATCH = 250
# More detail for the presentation stops and a cross-section of junctions.
FEATURED = set(
    "267 268 269 282 295 298 301 838 902 1624 1678 1680 1701 2002 2009 2477 2493 3393 3639 3640 3644 3645 3646 3649 3661 3667 4953 6110 835".split()
)


def focus():
    """Include the railway approaches, so details continue between stations."""
    cells = set()

    def around(x, z, radius):
        ix, iz = floor(x / PATCH), floor(z / PATCH)
        for i in range(-radius, radius + 1):
            for j in range(-radius, radius + 1):
                if i * i + j * j <= radius * radius + 1:
                    cells.add((ix + i, iz + j))

    def include(lat, lon, radius):
        around(*project(lon, lat), radius)

    areas = json.loads((MAP / "tracks.json").read_text(encoding="utf-8"))
    for name, pos in areas["markers"].items():
        include(*pos, 6 if name in FEATURED else 1)
    for name, lat, lon in (("Szeged", 46.239, 20.143), ("Hűvösvölgy", 47.542, 18.963)):
        include(lat, lon, 5)
    for k in ("3639|3640", "268|3640", "3644|3645", "3645|3646"):
        for lat, lon in areas["paths"].get(k, [])[::5]:
            include(lat, lon, 3)
    with gzip.open(DEST / "rail.json.gz") as f:
        mapped = json.load(f)
    for t in mapped["tunnels"]:
        for portal in t["portals"]:
            around(*portal["p"], 4 if t["record"] else 1)
    for _, _, raw in mapped["tables"]:
        around(raw[0] / 10, raw[1] / 10, 2)
    for way in mapped["ways"]:
        if way[1] == "tram" or way[2]:
            continue
        pts = zip(way[9][::2], way[9][1::2])
        for (x, z), (u, v) in pairwise(pts):
            n = max(1, ceil(hypot(u - x, v - z) / (10 * PATCH * 0.6)))
            for j in range(n):
                around((x + (u - x) * j / n) / 10, (z + (v - z) * j / n) / 10, 0)
    return cells


def local_height(t):
    for k, factor in (("height", 1), ("building:levels", 3.1)):
        try:
            v = float(t[k].replace("m", "").strip()) * factor
            if 1 <= v <= 140:
                return round(v)
        except (ValueError, KeyError):
            pass
    return 0


def compress(points, tolerance):
    from shapely import LineString

    if len(points) > 5:
        points = list(LineString(points).simplify(tolerance, preserve_topology=False).coords)
    # Anchor at the first whole metre and encode subsequent relative points.
    if len(points) < 2:
        return []
    x, z = map(round, points[0])
    output = [x, z]
    for a, b in points[1:]:
        u, v = round(a), round(b)
        if (u, v) != (x, z):
            output.extend((u - x, v - z))
            x, z = u, v
    return output


def crossing_roads():
    with gzip.open(DEST / "crossings.json.gz") as f:
        layer = json.load(f)
    decks = {r[0] for r in layer["streets"] if r[5]}
    nearby = {r[0] for r in layer["streets"]} | {r[5] for r in layer["grade"]}
    return decks, nearby


def town(folder):
    """Keep local streets, buildings and individual mapped trees near stations."""
    import osmium

    cells = focus()

    def near(p):
        return (floor(p[0] / PATCH), floor(p[1] / PATCH)) in cells

    # Features keyed by 1 km tile to keep searches local.
    layers = defaultdict(list)
    counts = Counter()

    def add(code, data, coords):
        if len(coords) < 4:
            return
        key = f"{coords[0] // 1000},{coords[1] // 1000}"
        layers[key].append([code, data, coords])
        counts[code] += 1

    decks, approaches = crossing_roads()
    reader = (
        osmium.FileProcessor(source(folder, PBF))
        .with_locations("sparse_mem_array")
        .with_filter(
            osmium.filter.KeyFilter(
                "building", "highway", "natural", "landuse", "leisure", "waterway", "building:part"
            )
        )
    )
    for o in reader:
        if o.is_relation():
            continue
        t = o.tags
        if o.is_node():
            if t.get("natural") == "tree":
                a, b = project(o.location.lon, o.location.lat)
                if near((a, b)):
                    k = f"{floor(a / 1000)},{floor(b / 1000)}"
                    layers[k].append(["t", 0, [round(a), round(b)]])
                    counts["t"] += 1
            continue
        if len(o.nodes) < 2 or not o.nodes[0].location.valid():
            continue
        p = project(o.nodes[0].lon, o.nodes[0].lat)
        building = t.get("building")
        road = t.get("highway")
        if building:
            if not near(p) or building in ("no", "construction", "ruins"):
                continue
            code = (
                "c"
                if building in ("roof", "carport")
                else "s"
                if building in ("train_station", "transportation")
                else "b"
            )
            data = local_height(t)
        elif road:
            if road.removesuffix("_link") not in WIDTHS or t.get("tunnel") == "yes":
                continue
            if o.id not in approaches and not near(p):
                last = o.nodes[-1].location
                if not last.valid() or not near(project(last.lon, last.lat)):
                    continue
            code = "h" if o.id in decks else "r"
            data = width(t)
        elif t.get("waterway") in ("river", "stream", "canal"):
            if not near(p):
                continue
            code, data = "w", 16 if t.get("waterway") == "river" else 4
        elif (
            t.get("landuse")
            in (
                "forest",
                "meadow",
                "grass",
                "village_green",
                "railway",
                "recreation_ground",
                "farmland",
                "vineyard",
                "orchard",
            )
            or t.get("natural") in ("wood", "grassland", "scrub")
            or t.get("leisure") in ("park", "pitch", "garden")
        ):
            if not near(p) or not o.is_closed():
                continue
            code = (
                "a"
                if t.get("landuse") == "railway"
                else "p"
                if t.get("landuse") in ("farmland", "vineyard", "orchard")
                else "f"
                if t.get("natural") == "wood" or t.get("landuse") == "forest"
                else "g"
            )
            data = 1 if t.get("landuse") in ("vineyard", "orchard") else 0
        else:
            continue
        pts = [project(n.lon, n.lat) for n in o.nodes if n.location.valid()]
        if code in ("r", "h"):
            # A road can run for kilometres with a crossing in the middle.
            # Tile short overlapping sections, so looking at the railway
            # never requires being close to the road's first mapped node.
            run = pts[:1]
            for a, b in pairwise(pts):
                length = hypot(a[0] - b[0], a[1] - b[1])
                steps = max(1, ceil(length / 425))
                for j in range(1, steps + 1):
                    q = (a[0] + (b[0] - a[0]) * j / steps, a[1] + (b[1] - a[1]) * j / steps)
                    if len(run) > 1 and hypot(run[0][0] - q[0], run[0][1] - q[1]) > 475:
                        add(code, data, compress(run, 0.7))
                        run = run[-1:]
                    run.append(q)
            add(code, data, compress(run, 0.7))
            continue
        coords = compress(pts, 0.7 if building else 4 if code in ("p", "f") else 1.65)
        if building and len(coords) < 8:
            continue
        add(code, data, coords)
    print("Station detail:", counts, flush=True)
    save("towns.json", layers)


def ground(folder):
    """Rasterise OSM areas in drawing order and keep main water outlines."""
    import osmium
    from PIL import Image, ImageDraw
    from shapely import LineString

    names = {
        "wood": 1,
        "forest": 1,
        "scrub": 2,
        "grassland": 2,
        "grass": 2,
        "meadow": 2,
        "park": 2,
        "farmland": 3,
        "vineyard": 4,
        "orchard": 4,
        "residential": 5,
        "industrial": 6,
        "commercial": 6,
        "railway": 6,
        "retail": 6,
        "water": 7,
        "wetland": 8,
        "riverbank": 7,
        "reservoir": 7,
        "basin": 7,
    }
    imgs = {k: Image.new("1", SIZE) for k in range(1, 9)}
    draw = {k: ImageDraw.Draw(im) for k, im in imgs.items()}
    water = []
    keys = ("natural", "landuse", "leisure", "waterway")
    reader = (
        osmium.FileProcessor(source(folder, PBF))
        .with_locations("sparse_mem_array")
        .with_areas(osmium.filter.KeyFilter(*keys))
        .with_filter(osmium.filter.EntityFilter(osmium.osm.AREA))
        .with_filter(osmium.filter.KeyFilter(*keys))
    )
    counts = Counter()
    for area in reader:
        code = next((names[v] for k in keys if (v := area.tags.get(k)) in names), None)
        if not code:
            continue
        for ring in area.outer_rings():
            outer = [project(n.lon, n.lat) for n in ring]
            if len(outer) < 3:
                continue
            inside = [[project(n.lon, n.lat) for n in hole] for hole in area.inner_rings(ring)]
            for j, pts in enumerate([outer, *inside]):
                pix = [(round((x - WEST) / RES), round((z - NORTH) / RES)) for x, z in pts]
                if len(pix) > 2:
                    draw[code].polygon(pix, fill=int(j == 0))
            if code == 7:
                size = LineString(outer).length
                if size > 200:
                    water.append(
                        [compress(outer, 4), *[compress(pts, 4) for pts in inside if len(pts) > 3]]
                    )
            counts[code] += 1
    out = Image.new("P", SIZE, 0)
    for k in (3, 4, 5, 6, 2, 1, 8, 7):
        out.paste(k, (0, 0, *SIZE), imgs[k])
    palette = [
        "e3e5e1",
        "bac9bd",
        "d5ded0",
        "dee1d8",
        "d5d9cd",
        "d8dad7",
        "d1d4d2",
        "93bcca",
        "c1d5ca",
    ]
    out.putpalette(bytes.fromhex("".join(palette)))
    DEST.mkdir(parents=True, exist_ok=True)
    out.save(DEST / "land.png", bits=4, optimize=True)
    print("Land cover:", counts, flush=True)
    save("water.json", dict(west=WEST, north=NORTH, pitch=RES, rings=water))


def roads(folder):
    """Keep the wider street network legible between the station and national scales."""
    import osmium

    decks, _ = crossing_roads()
    classes = {
        "motorway": 13,
        "trunk": 11,
        "primary": 9,
        "secondary": 8,
        "tertiary": 6,
        "unclassified": 5,
        "residential": 4,
    }
    water = {"river": 12, "canal": 6}
    tags = [("highway", value) for value in classes] + [("waterway", value) for value in water]
    reader = (
        osmium.FileProcessor(source(folder, PBF))
        .with_locations("sparse_mem_array")
        .with_filter(osmium.filter.EntityFilter(osmium.osm.WAY))
        .with_filter(osmium.filter.TagFilter(*tags))
    )
    cells = defaultdict(list)
    for way in reader:
        if way.tags.get("tunnel") == "yes":
            continue
        pts = [project(n.lon, n.lat) for n in way.nodes if n.location.valid()]
        if len(pts) < 2:
            continue
        width = classes.get(way.tags.get("highway")) or -water[way.tags["waterway"]]
        line = compress(pts, 5 if abs(width) > 5 else 8)
        if len(line) < 4:
            continue
        record = [width, line]
        if way.id in decks:
            record.append(True)
        cells[f"{line[0] // 5000},{line[1] // 5000}"].append(record)
    save("roads.json", cells)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path, default=Path("evidence"), nargs="?")
    cli.add_argument("--only", choices=["town", "ground", "roads"])
    options = cli.parse_args()
    if options.only in (None, "town"):
        town(options.folder)
    if options.only in (None, "ground"):
        ground(options.folder)
    if options.only in (None, "roads"):
        roads(options.folder)
