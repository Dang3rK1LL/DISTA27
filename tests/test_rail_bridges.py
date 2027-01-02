"""Check all shipped deck levels without the optional OSM tooling."""

import math
import unittest
from bisect import bisect_right
from itertools import pairwise

from scripts.rail_bridges import DANUBE, SHELL, read, terrain


def position(points, metres):
    for a, b in pairwise(points):
        length = math.dist(a, b)
        if length > metres:
            return tuple(x + (y - x) * metres / length for x, y in zip(a, b))
        metres -= length
    return points[-1]


def lift(profile, m):
    if not profile:
        return 0, 0
    j = max(0, min(len(profile) // 3 - 2, bisect_right(profile[::3], m) - 1)) * 3
    a, b, c, x, y, z = profile[j : j + 6]
    f = max(0, min(1, (m - a) / (x - a)))
    return (b + (y - b) * f) / 100, (c + (z - c) * f) / 100


class RailBridges(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.h = staticmethod(terrain())
        cls.layer = read("bridges")
        cls.rail = {r[0]: r for r in read("rail")["ways"]}
        cls.roads = read("crossings")
        cls.decks = {int(k): v[:2] for k, v in cls.layer["decks"].items()}
        cls.ramps = {int(k): v for k, v in cls.layer["ramps"].items()}
        cls.road = {
            -r[0]: cls.layer["street"][n] for n, r in enumerate(cls.roads["streets"]) if r[5]
        }

    def levels(self, k, cm):
        if k < 0:
            return [h / 100 for h in self.road[k]]
        if k in self.decks:
            return [h / 100 for h in self.decks[k]]
        line = self.rail[k][9]
        pts = [(x / 10, z / 10) for x, z in zip(line[::2], line[1::2])]
        flat, on = lift(self.ramps.get(k), cm)
        return flat, on + self.h(*position(pts, cm / 100))

    def test_every_mapped_deck_and_no_disused_route(self):
        actual = {k for k, r in self.rail.items() if r[6]}
        self.assertEqual(len(actual), 1630)
        self.assertEqual(actual | {SHELL}, set(self.decks))
        self.assertNotIn(SHELL, self.rail)
        self.assertTrue(self.layer["estimated"])
        self.assertEqual(len(self.layer["street"]), len(self.roads["streets"]))
        self.assertEqual(len(self.layer["junction"]), len(self.roads["junctions"]))
        self.assertFalse(set(self.ramps) & set(self.decks))
        for key, profile in self.ramps.items():
            self.assertIn(key, self.rail)
            self.assertFalse(self.rail[key][7])
            self.assertEqual(len(profile) % 3, 0)
            self.assertGreaterEqual(len(profile), 6)
            self.assertEqual(profile[0], 0)
            self.assertTrue(all(b > a for a, b in pairwise(profile[::3])))
            self.assertGreaterEqual(min(profile), 0)

    def test_rail_and_road_bridges_clear_the_lower_wire_in_both_modes(self):
        # The drawn wire is 6.1 m above its track, the slab at most
        # 1.15 m thick. Allow a further 0.75 m in the drawing.
        over = set()
        for high, low, x, y in self.layer["checks"]:
            upper = self.levels(high, x)
            lower = self.levels(low, y)
            for a, b in zip(upper, lower):
                self.assertGreaterEqual(a - b, 8, (high, low, x, y, upper, lower))
            if high > 0 and high != SHELL:
                over.add((high, low))
        self.assertEqual(len(over), 74)
        self.assertEqual(sum(lo in self.decks for _, lo in over), 6)
        self.assertEqual(self.layer["unresolved"], [])
        self.assertIn((42371852, 131174383), over)

    def test_danube_keeps_railway_spans_and_omits_urban_tracks(self):
        for key in DANUBE:
            flat, absolute, kind, under, roads, supports = self.layer["decks"][str(key)]
            self.assertEqual(kind, "truss")
            self.assertFalse(under)
            self.assertEqual(len(supports), 7)
            self.assertEqual(
                [round(x / supports[-1], 2) for x in supports], [0, 0.1, 0.3, 0.5, 0.7, 0.9, 1]
            )
            for i, k, m, d in self.layer["checks"]:
                if i == key:
                    self.assertGreater(min(abs(s - m) for s in supports), 900)
            self.assertGreater(flat, 1000)
            self.assertEqual(absolute, self.decks[949850402][1])
        for urban in (324046092, 324046093, 87763498, 743424930):
            self.assertNotIn(urban, self.rail)
            self.assertNotIn(urban, self.ramps)
            self.assertNotIn(urban, self.decks)

    def test_public_level_crossings_remain_at_the_rail_head(self):
        streets = {
            (x, z, f, h)
            for road, width, raw in self.layer["aprons"]
            for x, z, f, h in zip(raw[::4], raw[1::4], raw[2::4], raw[3::4])
        }
        for node, x, z, _, _, _, rails, _ in self.roads["grade"]:
            target = self.layer["grade"].get(str(node), [0, 0])
            if max(target):
                self.assertTrue((x, z, *target) in streets, (node, x, z, target))
            for k in rails:
                if k not in self.ramps:
                    continue
                raw = self.rail[k][9]
                pts = list(zip(raw[::2], raw[1::2]))
                i = pts.index((x, z))
                d = sum(math.dist(a, b) for a, b in pairwise(pts[: i + 1])) * 10
                for expected, actual in zip(target, lift(self.ramps[k], round(d))):
                    self.assertAlmostEqual(expected, 100 * actual, delta=1)

    def test_no_vertical_steps_at_the_deck_ends(self):
        elevations = {}
        for key, row in self.rail.items():
            if row[7]:
                continue
            coords = row[9]
            for end, point in enumerate((coords[:2], coords[-2:])):
                x, z = point
                if key in self.decks:
                    a, b = self.decks[key]
                    b -= round(100 * self.h(x / 10, z / 10))
                else:
                    p = self.ramps.get(key, [0, 0, 0])
                    a, b = p[-2:] if end else p[1:3]
                heights = (a, b)
                previous = elevations.setdefault(tuple(point), heights)
                self.assertEqual(heights, previous, (key, point, previous, heights))
        for k, r in self.ramps.items():
            for j in (1, 2):
                for a, b, x, y in zip(r[j::3], r[j + 3 :: 3], r[::3], r[3::3]):
                    self.assertLessEqual(abs(b - a), 0.035 * (y - x) + 1.05, (k, x, y, a, b))

    def test_switch_733_stays_on_the_four_original_yard_roads(self):
        for k in (131174470, 1026752732, 1026752733, 1027041400):
            p = self.rail[k][9]
            self.assertIn(
                (round((19.0997461 - 19.5) * 758000), round((47.2 - 47.4553576) * 1111000)),
                list(zip(p[::2], p[1::2])),
            )
            self.assertNotIn((-301963, -280355), list(zip(p[::2], p[1::2])))
