"""Offline geometry for the presentation map. No simulation or timetable edits.

Run .venv/Scripts/python -m scripts.atlas_data after scripts.verify_sources.
The viewer needs only the finished layers, not these build dependencies.
"""

import argparse
import csv
import gzip
import json
from collections import Counter, defaultdict
from hashlib import file_digest
from math import atan2, degrees
from pathlib import Path

from dista.gtfs import DEFAULT_DATA
from scripts.atlas_revisions import REVISED, corrected, identifier
from scripts.structures import register, tunnel_groups

MAP = DEFAULT_DATA / "cartography"
DEST = MAP / "atlas"
PBF = "infrastructure/hungary-260101.osm.pbf"
# Fixed local drawing plane in metres, north at negative Z. The viewer
# projects GTFS coordinates with the same constants. Never use as chainage.
LON, LAT, EAST, NORTH = 19.5, 47.2, 75800, 111100


def project(lon, lat):
    return (lon - LON) * EAST, (LAT - lat) * NORTH


def source(folder, name):
    with (DEFAULT_DATA.parent / "docs/source-files.csv").open(encoding="utf-8-sig") as src:
        expected = next(row["sha256"] for row in csv.DictReader(src) if row["path"] == name)
    path = folder / name
    with path.open("rb") as src:
        if file_digest(src, "sha256").hexdigest() != expected:
            raise ValueError(f"Different edition of {name}")
    return path


def save(name, value):
    DEST.mkdir(parents=True, exist_ok=True)
    raw = (
        value
        if isinstance(value, bytes)
        else json.dumps(value, separators=(",", ":"), ensure_ascii=False).encode()
    )
    file = DEST / (name + ".gz")
    file.write_bytes(gzip.compress(raw, compresslevel=6, mtime=0))
    print(f"{name}: {len(raw):,} bytes, {file.stat().st_size:,} compressed", flush=True)


def relief(folder):
    """Sample a regular grid, smoothing roofs and tree crowns at map scale."""
    import numpy as np
    from scipy.ndimage import gaussian_filter

    samples = 450
    grid = np.zeros((4 * samples + 1, 7 * samples + 1), dtype="<u2")
    names = []
    for lat in range(45, 49):
        for lon in range(16, 23):
            part = f"terrain/N{lat}E{lon:03}.hgt.gz"
            if not (folder / part).exists():
                continue
            with gzip.open(source(folder, part)) as tile:
                raw = np.frombuffer(tile.read(), dtype=">i2").reshape(3601, 3601)
            if raw.min() < 0:
                raise ValueError(f"Void in {part}")
            block = gaussian_filter(raw.astype("f"), sigma=3)[::8, ::8]
            i, j = (48 - lat) * samples, (lon - 16) * samples
            grid[i : i + samples + 1, j : j + samples + 1] = block.round()
            names.append(part)
    if len(names) != 22:
        raise ValueError("Missing or unexpected terrain tiles")
    # Keep a small margin around the Hungarian boundary.
    region = grid[135:1531, :]
    save("relief.bin", region.tobytes())
    save(
        "grid.json",
        dict(
            width=region.shape[1],
            height=len(region),
            north=48.7,
            west=16,
            samples=samples,
            tiles=names,
        ),
    )


def signal_type(tags):
    for category in (
        "main",
        "combined",
        "shunting",
        "distant",
        "main_repeated",
        "speed_limit",
        "electricity",
        "crossing",
        "whistle",
    ):
        label = "railway:signal:" + category
        if label in tags or any(k.startswith(label + ":") for k in tags):
            return tags.get(label + ":function", category), tags.get(label + ":form", "")
    return "unspecified", ""


def railway(folder):
    """Keep mapped tracks, including yard roads, separate from GTFS paths."""
    import osmium

    from scripts.atlas_scope import railway_furniture, read_scope

    file = source(folder, PBF)
    scope = read_scope(file)
    excluded_nodes = set()
    ways, platforms, signals = [], [], {}
    tables, connections, node_kinds = [], defaultdict(list), {}
    degree, ends = Counter(), {}
    underground, surface, buffers = {}, set(), set()
    headings = defaultdict(list)
    reader = (
        osmium.FileProcessor(file)
        .with_locations("sparse_mem_array")
        .with_filter(
            osmium.filter.KeyFilter(
                "railway",
                "disused:railway",
                "abandoned:railway",
                "construction:railway",
                "razed:railway",
                "proposed:railway",
            )
        )
    )
    for feature in reader:
        tags = feature.tags
        kind = tags.get("railway")
        if feature.is_node() and kind:
            node_kinds[feature.id] = kind
        if feature.is_way():
            # A table, track under construction or former line can explain
            # an end in the visible network. It grants no through route.
            if kind in ("turntable", "traverser", "subway", "funicular"):
                boundary = kind
            elif kind in ("rail", "narrow_gauge", "tram", "light_rail"):
                if feature.id not in scope:
                    excluded_nodes.update(n.ref for n in feature.nodes)
                    continue
                boundary = None
            else:
                boundary = next(
                    (
                        k
                        for k in (
                            "disused",
                            "abandoned",
                            "construction",
                            "razed",
                            "proposed",
                            "demolished",
                            "dismantled",
                        )
                        if kind == k
                        or tags.get(k + ":railway")
                        in ("rail", "narrow_gauge", "tram", "light_rail")
                    ),
                    None,
                )
            if boundary:
                for n in feature.nodes:
                    connections[n.ref].append([boundary, feature.id])
        if feature.is_node() and kind == "buffer_stop":
            buffers.add(feature.id)
        if feature.is_node() and kind == "signal":
            loc = feature.location
            category, form = signal_type(dict(tags))
            signals[feature.id] = [
                feature.id,
                round(loc.lon, 7),
                round(loc.lat, 7),
                category,
                form,
                tags.get("ref", ""),
                tags.get("railway:position:exact", ""),
                tags.get("railway:signal:position", ""),
                tags.get("railway:signal:direction", ""),
            ]
        if not feature.is_way() or kind not in {
            "rail",
            "narrow_gauge",
            "platform",
            "platform_edge",
            "turntable",
            "traverser",
        }:
            continue
        if any(not n.location.valid() for n in feature.nodes):
            raise ValueError(f"Incomplete geometry on way {feature.id}")
        nodes = corrected(
            folder, feature.id, [(n.ref, *project(n.lon, n.lat)) for n in feature.nodes]
        )
        if len(nodes) < 2:
            continue
        # Decimetres keep the two rails and turnout geometry visible up close.
        coords = [round(10 * c) for node in nodes for c in node[1:]]
        if kind in ("traverser", "turntable"):
            tables.append([feature.id, kind, coords])
            continue
        if kind in {"platform", "platform_edge"}:
            if (
                tags.get("level", "").startswith("-")
                or tags.get("subway") == "yes"
                or (
                    tags.get("train") != "yes"
                    and (tags.get("tram") == "yes" or tags.get("light_rail") == "yes")
                )
            ):
                continue
            platforms.append([feature.id, tags.get("ref", ""), coords, kind == "platform_edge"])
            continue
        tunnel = tags.get("tunnel", "no")
        if tunnel not in ("no", "yes", "building_passage", "covered"):
            raise ValueError(f"Review tunnel type on way {feature.id}")
        if tunnel == "yes":
            underground[feature.id] = (dict(tags), nodes)
        else:
            surface.update(n[0] for n in nodes)
        covered = (
            "building_passage"
            if tunnel == "building_passage"
            else "covered"
            if tunnel == "covered" or tags.get("covered") == "yes"
            else ""
        )
        for j, (ref, *_rest) in enumerate(nodes):
            if j in (0, len(nodes) - 1):
                degree[ref] += 1
                ends[ref] = (feature.id, int(j != 0))
            else:
                degree[ref] += 2
            if ref in signals:
                _, x0, z0 = nodes[max(0, j - 1)]
                _, x1, z1 = nodes[min(j + 1, len(nodes) - 1)]
                headings[ref].append(round(degrees(atan2(z1 - z0, x1 - x0)), 1))
        ways.append(
            [
                feature.id,
                kind,
                tags.get("service", ""),
                tags.get("ref", ""),
                tags.get("gauge", ""),
                tags.get("electrified", ""),
                tags.get("bridge", "no") != "no",
                tunnel == "yes",
                tags.get("maxspeed", ""),
                coords,
                covered,
                int(nodes[0][0] in buffers) + 2 * int(nodes[-1][0] in buffers),
                tags.get("bridge:name", "") if "bridge" in tags else "",
            ]
        )
    signals = {k: r for k, r in signals.items() if k not in excluded_nodes or k in headings}
    tables, platforms, signals = railway_furniture(
        ways, tables, platforms, signals, headings, connections
    )
    for key, record in signals.items():
        # A point at a junction may have several incompatible bearings.
        angles = headings[key]
        angle = (
            angles[0]
            if angles and all(abs((a - angles[0] + 180) % 360 - 180) < 12 for a in angles)
            else None
        )
        record.append(angle)
    print("Mapped signals:", Counter(r[3] for r in signals.values()), flush=True)
    terminals = [
        [node, *ends[node], node_kinds.get(node, ""), connections.get(node, [])]
        for node in sorted(ends)
        if degree[node] == 1
    ]
    print("Physical ends:", len(terminals), "Tables:", len(tables), flush=True)
    tunnels = tunnel_groups(underground, surface, register())
    print(
        "Tunnel groups:",
        len(tunnels),
        "Portals:",
        sum(len(g["portals"]) for g in tunnels),
        flush=True,
    )
    save(
        "rail.json",
        dict(
            revisions={k: identifier(k) for k in sorted(REVISED) if k in scope},
            scope=dict(sorted(scope.items())),
            ways=ways,
            platforms=platforms,
            signals=list(signals.values()),
            tunnels=tunnels,
            terminals=terminals,
            tables=tables,
        ),
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path, default=Path("evidence"), nargs="?")
    cli.add_argument("--only", choices=["rail", "relief"])
    args = cli.parse_args()
    if args.only != "rail":
        relief(args.folder)
    if args.only != "relief":
        railway(args.folder)
