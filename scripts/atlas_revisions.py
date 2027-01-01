"""Reviewed OSM geometry corrections limited to two locations in the drawing.

Never mix a new way into the graph by proximity. Each replacement has the
same bounding node IDs, in the original direction. Keep the operating graph
and GTFS coordinates unchanged.
"""

from functools import lru_cache
from xml.etree import ElementTree

FERENCVAROS = {1026752732, 1026752733, 1027041400, 131174470}
SWITCH = 1444211007
CSENGELE = {
    # Two switches on line 140 bound the revised station layout.
    156546582: (12124485613, 12124485604),
    1309354455: (10224100930, 12124485604),
    1309354456: (12124485613, 12124485603),
    1309354457: (12124459377, 12124459381),
    851994263: (12124485601, 12124485957),  # adjoining pedestrian crossing
}
REVISED = FERENCVAROS | set(CSENGELE)


def identifier(i):
    if i == 1026752732:
        return "references/osm-ferencvaros-1026752732.osm"
    return f"references/osm-crossing-{i}.osm"


@lru_cache
def revision(folder, i):
    from scripts.atlas_data import project, source

    root = ElementTree.parse(source(folder, identifier(i))).getroot()
    way = root.find("way")
    if int(way.get("id")) != i:
        raise ValueError(f"Different way in {identifier(i)}")
    nodes = {int(n.get("id")): n for n in root.findall("node")}
    if i in FERENCVAROS:
        node = nodes[SWITCH]
        if node.get("version") != "6" or node.get("changeset") != "180848387":
            raise ValueError("Check Ferencváros switch 733")
        return [(SWITCH, *project(float(node.get("lon")), float(node.get("lat"))))]
    out = []
    for nd in way.findall("nd"):
        k = int(nd.get("ref"))
        n = nodes[k]
        out.append((k, *project(float(n.get("lon")), float(n.get("lat")))))
    a, b = CSENGELE[i]
    start, end = locate(out, a), locate(out, b)
    if start > end:
        return list(reversed(out[end : start + 1]))
    return out[start : end + 1]


def locate(points, node):
    (index,) = (j for j, p in enumerate(points) if p[0] == node)
    return index


def corrected(folder, i, points):
    if i not in REVISED:
        return points
    replacement = revision(folder, i)
    first, last = locate(points, replacement[0][0]), locate(points, replacement[-1][0])
    if first > last:
        raise ValueError("Check direction of revised section")
    if i in FERENCVAROS:
        from scripts.atlas_data import project

        original = project(19.1016322, 47.452345)
        if any(abs(a - b) > 0.1 for a, b in zip(points[first][1:], original)):
            raise ValueError("Switch 733 no longer needs the January correction")
    old_nodes = {n for n, *_ in points[first : last + 1]}
    if not old_nodes.issubset(p[0] for p in replacement):
        raise ValueError(f"Missing original nodes on revised way {i}")
    return points[:first] + replacement + points[last + 1 :]
