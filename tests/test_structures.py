"""Check continuity at way splits, across both tracks, and in the installed map."""

import gzip
import json
import unittest
from collections import Counter

from dista.gtfs import DEFAULT_DATA
from scripts.structures import register, tunnel_groups


class StructureTests(unittest.TestCase):
    def test_endpoints_and_tables_use_exact_map_nodes(self):
        with gzip.open(DEFAULT_DATA / "cartography/atlas/rail.json.gz") as f:
            geo = json.load(f)
        ways = {w[0]: w for w in geo["ways"]}
        tables = {i: (kind, set(zip(raw[::2], raw[1::2]))) for i, kind, raw in geo["tables"]}
        self.assertEqual(Counter(k for k, p in tables.values()), {"turntable": 44, "traverser": 14})
        terminals = geo["terminals"]
        self.assertEqual(len(terminals), 6531)
        self.assertEqual(len({t[0] for t in terminals}), len(terminals))
        attached = set()
        for node, wid, side, kind, connections in terminals:
            row = ways[wid]
            self.assertEqual(bool(row[11] & (1 << side)), kind == "buffer_stop")
            end = tuple(row[9][-2:] if side else row[9][:2])
            for category, key in connections:
                if category in ("turntable", "traverser"):
                    self.assertEqual(category, tables[key][0])
                    self.assertIn(end, tables[key][1])
                    attached.add(node)
                self.assertNotIn(key, ways)
        self.assertGreater(len(attached), 500)

    def test_change_in_speed_does_not_create_a_portal(self):
        tags = dict(railway="rail", ref="30")
        underground = {
            22: (dict(tags, maxspeed="20"), [(7, 0, 0), (8, 20, 0)]),
            23: (dict(tags, maxspeed="40"), [(8, 20, 0), (9, 40, 0)]),
        }
        (tunnel,) = tunnel_groups(underground, {7, 9}, [])
        self.assertEqual(tunnel["ways"], [22, 23])
        self.assertEqual([q["nodes"] for q in tunnel["portals"]], [[7], [9]])
        self.assertEqual(tunnel_groups(underground, {7}, [])[0]["portals"][0]["nodes"], [7])
        self.assertEqual(len(tunnel_groups(underground, {7}, [])[0]["portals"]), 1)

    def test_registered_mouths_join_surface_rails(self):
        with gzip.open(DEFAULT_DATA / "cartography/atlas/rail.json.gz") as f:
            geo = json.load(f)
        ways = {w[0]: w for w in geo["ways"]}
        underground = Counter(k for t in geo["tunnels"] for k in t["ways"])
        self.assertEqual(underground, Counter(k for k, w in ways.items() if w[7]))
        self.assertEqual(len(underground), 116)
        self.assertEqual(sum(row[10] == "building_passage" for row in ways.values()), 594)
        self.assertFalse(any(row[10] and row[7] for row in ways.values()))
        self.assertEqual(sum(row[6] for row in ways.values()), 2007)
        surface = set()
        for w in ways.values():
            if not w[7]:
                surface.update(zip(w[9][::2], w[9][1::2]))
        records = register()
        self.assertEqual(len(records), 17)
        official = [t for t in geo["tunnels"] if t["record"]]
        self.assertEqual(len(official), 16)
        self.assertNotIn(359443042, ways)  # Sáta, mapped disused
        for t in official:
            self.assertIn(t["record"], records)
            self.assertEqual(len(t["portals"]), 2)
            for k in t["ways"]:
                way = ways[k]
                self.assertEqual(way[3], t["record"]["line"].split("/")[0])
                for pt in (way[9][:2], way[9][-2:]):
                    if tuple(pt) in surface:
                        self.assertTrue(
                            any(
                                sum((a / 10 - b) ** 2 for a, b in zip(pt, portal["p"])) < 9
                                for portal in t["portals"]
                            )
                        )
        deli = next(t for t in official if t["line"] == "30")
        self.assertEqual(len(deli["ways"]), 4)
        self.assertEqual([len(q["nodes"]) for q in deli["portals"]], [2, 2])
        r = deli["record"]
        self.assertEqual(
            (r["start_m"], r["end_m"], r["length_m"], r["height_min_m"]), (1425, 1786, 361, 7)
        )
        self.assertEqual(r["era_tunnel_ids"], "22766110")
