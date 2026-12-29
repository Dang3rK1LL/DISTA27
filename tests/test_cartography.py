import unittest

from dista.gtfs import Station
from dista.network import Link, Network
from dista.server import timetable_payload
from scripts.cartography import TrackMap, simplify


class CartographyTests(unittest.TestCase):
    def test_map_only_changes_display_coordinates(self):
        stops = {"a": Station("A", 47, 19), "b": Station("B", 48, 20), "c": Station("C", 49, 21)}
        net = Network(
            "day",
            "version",
            stops,
            {},
            {
                ("a", "b"): Link(1200, [(47, 19), (48, 20)]),
                ("b", "c"): Link(2500, [(48, 20), (49, 21)]),
            },
            {},
        )
        original = timetable_payload(net)
        layer = {
            "markers": {"b": [48.1, 20.1]},
            "paths": {"a|b": [[47, 19], [47.2, 19.5], [48.1, 20.1]]},
        }
        payload = timetable_payload(net, layer)
        self.assertEqual(payload["mapped"], 1)
        first, second = payload["links"]
        self.assertEqual(first[6][-1], second[6][0])
        self.assertEqual(first[6][1], [19.5, 47.2])
        self.assertEqual((first[2], first[5], first[11]), (1200, "osm", "chord"))
        self.assertEqual(second[5], "chord")
        self.assertEqual(timetable_payload(net), original)

    def test_avoid_yard_shortcut_and_preserve_bends(self):
        a, b, c = (47, 19), (47.001, 19.0004), (47.002, 19)
        graph = TrackMap(
            [(None, ("", [(1, a), (2, b), (3, c)])), (None, ("yard", [(1, a), (3, c)]))]
        )
        path = graph.route({1: 0}, {3: 0}, 400)
        self.assertEqual(simplify(path), [a, b, c])
        self.assertEqual(graph.route({1: 0}, {3: 0}, 100), [])
