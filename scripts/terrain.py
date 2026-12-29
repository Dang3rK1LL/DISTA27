"""Sample a public surface model and estimate sustained bends from rail vertices.

Input is the unsimplified path file produced by scripts.cartography --raw.
The offline simulation needs neither the raster tiles nor a geospatial library.
"""

import argparse
import gzip
import json
from bisect import bisect_left
from collections import Counter
from functools import lru_cache
from hashlib import sha256
from itertools import accumulate, pairwise
from math import ceil, cos, dist, floor, hypot, radians
from pathlib import Path
from statistics import median
from struct import unpack_from
from urllib.request import urlopen

from dista.gtfs import DEFAULT_DATA

SOURCE = "https://s3.amazonaws.com/elevation-tiles-prod/skadi/"
SAMPLES = 3601  # one arc-second, including the shared border
STEP = 100  # metres, approximate


class Elevation:
    """Mapzen elevation tiles are big-endian signed 16-bit integers."""

    def __init__(self, folder, download=False):
        self.folder = folder
        self.download = download
        self.tiles = {}

    @lru_cache(maxsize=5)
    def read(self, tile):
        path = self.folder / (tile + ".hgt.gz")
        if not path.is_file() and self.download:
            path.parent.mkdir(parents=True, exist_ok=True)
            with urlopen(SOURCE + tile[:3] + "/" + path.name, timeout=60) as response:
                raw = response.read()
            if len(gzip.decompress(raw)) != 2 * SAMPLES**2:
                raise ValueError(f"Unexpected elevation grid {tile}")
            path.write_bytes(raw)
        raw = path.read_bytes()
        self.tiles[tile] = sha256(raw).hexdigest()
        grid = gzip.decompress(raw)
        if len(grid) != 2 * SAMPLES**2:
            raise ValueError(f"Unexpected elevation grid {tile}")
        return grid

    def metres(self, lat, lon):
        north, east = floor(lat), floor(lon)
        tile = f"N{north:02d}E{east:03d}"
        grid = self.read(tile)
        x = round((lon - east) * (SAMPLES - 1))
        y = round((1 - (lat - north)) * (SAMPLES - 1))
        z = unpack_from(">h", grid, 2 * (SAMPLES * y + x))[0]
        return z if z != -32768 else None


def radius(a, b, c):
    """Signed radius through three points in a local metric plane."""
    x, y = b[0] - a[0], b[1] - a[1]
    u, v = c[0] - a[0], c[1] - a[1]
    cross = x * v - y * u
    if abs(cross) < 1e-8:
        return None
    return hypot(x, y) * hypot(u, v) * hypot(x - u, y - v) / (2 * cross)


def sustained_bend(point, mark):
    """Require similar curvature on two baselines, rejecting isolated kinks."""
    near = radius(point(mark - 100), point(mark), point(mark + 100))
    far = radius(point(mark - 200), point(mark), point(mark + 200))
    if not near or not far or not 0.7 <= near / far <= 1.3:
        return 0
    return round(far) if 120 <= abs(far) <= 6000 else 0


def sample(path, elevation):
    lat, lon = path["points"][0]
    scale = 111195 * cos(radians(lat))
    xy = [((x - lon) * scale, (y - lat) * 111195) for y, x in path["points"]]
    offsets = list(accumulate((dist(a, b) for a, b in pairwise(xy)), initial=0))
    total = offsets[-1]
    if total < 25 or max(path["ends"]) > 250:
        return "endpoint"
    if abs(total - path["length"]) > max(300, 0.15 * path["length"]):
        return "length"

    def point(mark):
        mark = min(max(0, mark), total)
        j = max(1, bisect_left(offsets, mark))
        r = (mark - offsets[j - 1]) / (offsets[j] - offsets[j - 1] or 1)
        (a, b), (c, d) = xy[j - 1 : j + 1]
        return a + (c - a) * r, b + (d - b) * r

    count = ceil(total / STEP)
    heights, bends = [], []
    for i in range(count + 1):
        m = i * total / count
        samples = []
        for shift in (-60, -30, 0, 30, 60):
            x, y = point(m + shift)
            h = elevation.metres(lat + y / 111195, lon + x / scale)
            if h is not None:
                samples.append(h)
        heights.append(round(median(samples)) if samples else None)
        bends.append(sustained_bend(point, m) if 200 <= m <= total - 200 else 0)
    # A mapped turnout or an isolated vertex is weak curvature evidence.
    radii = [0] * len(bends)
    for i, value in enumerate(bends[1:-1], 1):
        if value and any(0.65 <= other / value <= 1.35 for other in (bends[i - 1], bends[i + 1])):
            radii[i] = abs(value)
    return dict(metres=round(total), heights=heights, radii=radii)


def generate(raw, elevation, output):
    paths = json.loads(raw.read_text(encoding="utf-8"))
    profiles = {}
    excluded = Counter()
    # Group neighbouring links to reuse the same elevation tiles.
    for key, path in sorted(paths.items(), key=lambda x: tuple(map(floor, x[1]["points"][0]))):
        result = sample(path, elevation)
        if isinstance(result, str):
            excluded[result] += 1
        else:
            profiles[key] = result
    asset = dict(
        attribution="© OpenStreetMap contributors (ODbL) · Mapzen terrain, EU-DEM and USGS",
        tiles=dict(sorted(elevation.tiles.items())),
        profiles=dict(sorted(profiles.items())),
    )
    output.parent.mkdir(exist_ok=True, parents=True)
    output.write_text(
        json.dumps(asset, separators=(",", ":"), ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(f"{len(profiles)} profiles from {len(paths)} routes. Excluded", dict(excluded))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("raw", type=Path)
    parser.add_argument("folder", type=Path, help="Local directory of Mapzen HGT tiles")
    parser.add_argument("--download", action="store_true", help="Fetch missing tiles from AWS")
    parser.add_argument(
        "--output", type=Path, default=DEFAULT_DATA / "cartography" / "profiles.json"
    )
    args = parser.parse_args()
    generate(args.raw, Elevation(args.folder, args.download), args.output)
