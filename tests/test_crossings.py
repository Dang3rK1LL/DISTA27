"""Check both the street rule and every elevated endpoint in the shipped atlas."""

import gzip
import json
import unittest
from collections import Counter, defaultdict

from dista.gtfs import DEFAULT_DATA
from scripts.crossings import approach_distances, grade_layer, street_sections


class CrossingTests(unittest.TestCase):
    def test_follow_shared_street_nodes_without_raising_a_level_crossing(self):
        road = {"highway": "tertiary"}
        streets = {
            10: (road, [(1, 0, 0), (2, 20, 0)]),
            11: (road, [(2, 20, 0), (3, 24, 0), (4, 160, 0)]),
            12: (road, [(3, 24, 0), (5, 24, 14)]),
            13: (road, [(6, 24, 0), (7, 32, 1)]),
        }
        cost = approach_distances(streets, {10}, {5})
        self.assertEqual(cost[2], 0)
        self.assertAlmostEqual(cost[3], 4 / 85)
        self.assertTrue({4, 5, 6, 7}.isdisjoint(cost))
        (branch,) = street_sections(*streets[12], cost, False)
        self.assertGreater(branch[0][2], 0)
        self.assertEqual(branch[-1], [240, 140, 0])
        (main,) = street_sections(*streets[11], cost, False)
        self.assertIn(branch[0], main)
        self.assertEqual(main[0], [200, 0, 1000])
        self.assertEqual(main[-1][2], 0)

    def test_a_nearby_road_is_insufficient_for_a_level_crossing(self):
        railway = {12: ("", False, [(1, 0, 0), (2, 20, 0)])}
        roads = {42: ({"highway": "path"}, [(1, 0, 0), (3, 0, 15)])}
        crossings = {2: "crossing", 3: "level_crossing"}
        self.assertFalse(grade_layer(roads, railway, crossings))
        crossings[1] = "crossing"
        (record,) = grade_layer(roads, railway, crossings)
        self.assertEqual(record[0], 1)
        self.assertEqual(record[5:7], [42, [12]])

    def test_every_deck_end_meets_an_approach_or_a_reviewed_endpoint(self):
        folder = DEFAULT_DATA / "cartography/atlas"
        with gzip.open(folder / "crossings.json.gz") as f:
            layer = json.load(f)
        with gzip.open(folder / "rail.json.gz") as f:
            rail = json.load(f)
        tracks = {row[0]: row for row in rail["ways"]}
        decks = {}
        seen = defaultdict(set)
        for key, name, kind, width, walk, below, raw in layer["streets"]:
            self.assertGreaterEqual(len(raw), 6)
            self.assertEqual(len(raw) % 3, 0)
            for x, z, h in zip(raw[::3], raw[1::3], raw[2::3]):
                seen[x, z, h].add(key)
                self.assertTrue(0 <= h <= 1000)
            if below:
                decks[key] = (name, raw, below)
                self.assertEqual(set(raw[2::3]), {1000})
                self.assertTrue(all(not tracks[i][7] for i in below))
        self.assertEqual(len(decks), 731)
        unmatched = set()
        for key, (_, raw, _) in decks.items():
            for side, p in enumerate((raw[:3], raw[-3:])):
                if not seen[tuple(p)] - {key}:
                    unmatched.add((key, side))
        self.assertEqual(unmatched, {(i, side) for i, n, side, k, w in layer["ends"]})
        self.assertEqual(
            Counter(r[3] for r in layer["ends"]),
            {"building": 7, "lift": 1, "platform": 1, "unresolved": 2},
        )
        name, span, below = decks[60255961]
        self.assertEqual(name, "Márvány utca")
        self.assertIn(25427610, seen[tuple(span[:3])])
        self.assertIn(60255927, seen[tuple(span[-3:])])
        self.assertIn(60255955, below)
        self.assertEqual(len(layer["grade"]), 13846)
        for node, x, z, angle, w, road, rails, tag in layer["grade"]:
            self.assertNotIn(road, decks)
            self.assertTrue(rails)
            self.assertTrue(all(not any(tracks[i][6:8]) for i in rails))
