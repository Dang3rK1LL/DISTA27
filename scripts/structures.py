"""Identify rail structures from mapped ways, without inferring any train movements."""

import csv
from collections import defaultdict
from math import atan2, cos, dist, sin
from pathlib import Path

TUNNELS = Path(__file__).resolve().parents[1] / "data/cartography/tunnels.csv"


def register(path=TUNNELS):
    """Manually matched national entries. A duplicate way or conflicting line is an error."""
    result = []
    used = set()
    with path.open(encoding="utf-8-sig", newline="") as src:
        for record in csv.DictReader(src):
            ways = [int(x) for x in record["osm_ways"].split()]
            if not ways or used.intersection(ways):
                raise ValueError(f"Ambiguous tunnel {ways}")
            used.update(ways)
            for key in ("start_m", "end_m", "page"):
                record[key] = int(record[key])
            for key in ("length_m", "height_min_m", "height_max_m"):
                record[key] = float(record[key])
            if not (
                record["end_m"] > record["start_m"] >= 0
                and record["length_m"] > 0
                and 0 < record["height_min_m"] <= record["height_max_m"]
            ):
                raise ValueError(f"Invalid tunnel dimensions {ways}")
            record["osm_ways"] = ways
            result.append(record)
    return result


def tunnel_groups(underground, surface, records):
    """Join connected underground segments. The two parallel tracks at
    Déli share one documented horseshoe bore.

    An end at a change in speed or way ID inside a tunnel is not a portal.
    A portal requires an actual surface rail at the very same map node.
    """
    members = defaultdict(set)
    sources = {}
    neighbors = defaultdict(set)
    for way, (_, points) in underground.items():
        for node, x, z in points:
            members[node].add(way)
    for ids in members.values():
        for way in ids:
            neighbors[way].update(ids)
    for record in records:
        ids = record["osm_ways"]
        if record["status"] == "disused":
            if any(k in underground for k in ids):
                raise ValueError(f"Review the disused tunnel {ids}")
            continue
        for k in ids:
            if k not in underground or underground[k][0].get("ref") != record["line"].split("/")[0]:
                raise ValueError(f"Tunnel reference mismatch {k}")
            sources[k] = record
            neighbors[k].update(ids)
    left = set(underground)
    groups = []
    while left:
        todo, ways = [min(left)], []
        while todo:
            k = todo.pop()
            if k not in left:
                continue
            left.remove(k)
            ways.append(k)
            todo.extend(neighbors[k].intersection(left))
        ways.sort()
        facts = next((sources[k] for k in ways if k in sources), None)
        if facts and set(facts["osm_ways"]) != set(ways):
            raise ValueError(f"Review underground connections for {ways}")
        tags = underground[ways[0]][0]
        name = tags.get("tunnel:name") or (
            tags.get("name", "") if "alagút" in tags.get("name", "") else ""
        )
        mouths = []
        for k in ways:
            pts = underground[k][1]
            for ordered in (pts, pts[::-1]):
                node, x, z = ordered[0]
                if node not in surface or len(members[node]) > 1:
                    continue
                # Direction into the bore, looking past any coincident points.
                _, u, v = next((p for p in ordered if dist(p[1:], (x, z)) >= 3), ordered[-1])
                angle = atan2(v - z, u - x)
                mouths.append((node, x, z, angle))
        portals = combine_mouths(mouths)
        if facts and len(portals) != 2:
            raise ValueError(f"Expected two portals for {ways}, got {portals}")
        groups.append(
            dict(
                id=ways[0],
                name=name,
                ways=ways,
                line=tags.get("ref", ""),
                category=tags["railway"],
                service=tags.get("service", ""),
                portals=portals,
                record=facts,
            )
        )
    return groups


def combine_mouths(mouths):
    """One portal mesh at adjacent, parallel track mouths of the same tunnel."""
    portals = []
    while mouths:
        start = mouths.pop(0)
        node, x, z, a = start
        other = next((m for m in mouths if dist((x, z), m[1:3]) < 6 and cos(a - m[3]) > 0.95), None)
        ids = [node]
        gap = 0
        if other:
            mouths.remove(other)
            ref, u, v, b = other
            gap = dist((x, z), (u, v))
            x, z = (x + u) / 2, (z + v) / 2
            a = atan2(sin(a) + sin(b), cos(a) + cos(b))
            ids.append(ref)
        portals.append(
            dict(nodes=ids, p=[round(x, 2), round(z, 2)], angle=round(a, 5), gap=round(gap, 2))
        )
    return sorted(portals, key=lambda p: p["p"][1])
