"""Independently verify the shipped physical railway and the display paths."""

import json
import unittest
from collections import Counter

from scripts.atlas_scope import GAUGE_SEEDS, STREET_STOPS, select
from scripts.cartography import DESTINATION, distance
from scripts.rail_bridges import read


class ScopeTests(unittest.TestCase):
    def test_connections_do_not_turn_a_tram_or_private_spur_into_mainline(self):
        def track(a, b, mode="rail", **attributes):
            return {"railway": mode, **attributes}, [(a,), (b,)]

        tracks = {
            1: track(10, 11, operator="MÁV"),
            2: track(11, 12, service="siding"),
            3: track(12, 13, operator="BKV"),
            4: track(12, 14, "tram", operator="MÁV"),
            5: track(11, 15, operator="GYSEV"),
            6: track(11, 16, "light_rail", operator="MÁV-HÉV"),
            7: track(12, 17, usage="industrial"),
            8: track(12, 18, "narrow_gauge"),
            9: track(13, 19),
            10: track(12, 20, gauge="1520"),
            11: track(12, 21, service="spur"),
        }
        self.assertEqual(select(tracks), {1: "MÁV", 2: "connected rail", 5: "GYSEV"})

    def test_no_tram_or_suburban_railway_geometry_survives(self):
        geo = read("rail")
        ways = {w[0]: w for w in geo["ways"]}
        self.assertEqual(Counter(r[1] for r in ways.values()), {"rail": 15127, "narrow_gauge": 136})
        self.assertEqual(set(map(int, geo["scope"])), set(ways))
        self.assertTrue(GAUGE_SEEDS.keys() <= ways.keys())
        self.assertIn(949850402, ways)
        self.assertIn(1059980559, ways)
        for k in (208307631, 623793088, 324046092, 324046093, 87763498, 743424930, 984880544):
            self.assertTrue(k not in ways, k)

        # No rail line, portal, trackside equipment or old raised street
        # at Fővám tér. A road crossing the river belongs to another layer.
        def nearby(x, z):
            return (x + 33566) ** 2 + (z + 31860) ** 2 < 270**2

        for w in ways.values():
            self.assertFalse(
                any(nearby(x / 10, z / 10) for x, z in zip(w[9][::2], w[9][1::2])), w[0]
            )
        for t in geo["tunnels"]:
            self.assertTrue(all(i in ways for i in t["ways"]))
            self.assertFalse(any(nearby(*p["p"]) for p in t["portals"]))
        for _, lon, lat, *_ in geo["signals"]:
            self.assertFalse(nearby((lon - 19.5) * 75800, (47.2 - lat) * 111100))
        for _, _, _, _, _, _, raw in read("crossings")["streets"]:
            self.assertFalse(any(nearby(x / 10, z / 10) for x, z in zip(raw[::3], raw[1::3])))

    def test_the_display_path_uses_the_rail_yard_in_szeged(self):
        layer = json.loads(DESTINATION.read_text(encoding="utf-8"))
        self.assertEqual(set(layer["streetStops"]), STREET_STOPS)
        for key in layer["paths"]:
            self.assertFalse(set(key.split("|")) & STREET_STOPS)
        self.assertTrue(STREET_STOPS.isdisjoint(layer["markers"]))
        for k in ("vpe-17210", "vpe-12641", "3885"):
            self.assertLess(distance(layer["references"][k][-2:], layer["markers"][k]), 150)
        for key in ("7258|vpe-18540", "7258|vpe-17210", "6110|vpe-17210", "1865|3885", "3885|4729"):
            self.assertTrue(key in layer["paths"], key)
