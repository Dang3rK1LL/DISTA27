"""Check real signal intervals, simple timetables and rear clearance."""

import unittest
from dataclasses import replace
from itertools import pairwise

from dista.gtfs import DEFAULT_DATA
from dista.model import Delay, Scenario, Settings, run
from dista.occupancy import blocks, check_blocks
from dista.signals import (
    Span,
    Survey,
    clearance_times,
    make_spans,
    required_time,
    surveys,
)
from tests.test_model import line


def lengths(bounds):
    return [b - a for a, b in pairwise(bounds)]


class LayoutTests(unittest.TestCase):
    def test_station_limits_and_open_line(self):
        layouts = surveys(DEFAULT_DATA)
        budapest = layouts["Budapest-Keleti", "Kőbánya felső"]
        forward, reverse = budapest.offsets(4600)
        self.assertEqual(forward, (1812, 2639, 3308, 4049))
        self.assertEqual(lengths(reverse), [741, 669, 827])
        self.assertEqual(layouts["Budapest-Nyugati", "Rákosrendező"].offsets(3100)[0], (2311, 2744))
        open_line = layouts["Kaba", "Hajdúszoboszló"].offsets(13000)[0]
        self.assertEqual(lengths(open_line)[1:-1], [1930, 1910, 1920, 1920])
        self.assertGreater(len(layouts), 100)

    def test_opposite_directions_are_not_interleaved(self):
        record = surveys(DEFAULT_DATA)["Bicske", "Szárliget"]
        forward, reverse = record.offsets(11300)
        self.assertNotEqual(lengths(forward), lengths(reverse)[::-1])
        self.assertGreater(min(lengths(forward) + lengths(reverse)), 1000)
        self.assertIsNone(record.offsets(1000))

    def test_falling_chainage_and_uniform_remainder(self):
        f, r = Survey(("x", "y"), (4000, 3100, 1300), (1300, 3100, 4000), None, "", "").offsets(
            4000
        )
        self.assertEqual(lengths(f), [650, 900, 1800, 650])
        self.assertEqual(lengths(r), lengths(f)[::-1])
        span = Span(("x", "y"), (0, 4000), "posts", "", "", forward=(150, 1230, 3800))
        self.assertEqual(span.boundaries("uniform", 1500)[0], (150, 1650, 3150, 3800))
        with self.assertRaises(ValueError):
            Settings(blocks="random")

    def test_multi_block_braking(self):
        marks = (0, 600, 1350, 3000)
        clear = (0, 70, 152, 325)
        self.assertEqual(required_time(marks, clear, 0, 600), 70)
        self.assertEqual(required_time(marks, clear, 0, 601), 152)
        self.assertEqual(required_time(marks, clear, 2, 2200), 325)

    def test_rear_still_inside_block_at_dwell(self):
        # Front stops 20 metres beyond the signal. A 90 m train needs
        # 70 metres after its dwell for its rear to clear the signal.
        path = [(0, 0), (1000, 100), (1000, 300), (2000, 400)]
        self.assertEqual(clearance_times((0, 980, 2000), path, 90), [0, 307, 409])

    def test_passenger_halt_is_not_its_own_block(self):
        net = line(
            [("A", 0), ("B", 300, 120), ("C", 720)], [("A", 90), ("B", 390), ("C", 690)], tracks=2
        )
        net.stations["B"] = replace(net.stations["B"], meeting="halt")
        for link in net.links.values():
            link.spacing = "station"
        fixed = run(net)
        self.assertEqual(fixed.events["x"][0].departure, 725)
        self.assertEqual(fixed.events["x"][0].cause, "block")
        self.assertEqual(check_blocks(net, fixed), 2)
        self.assertEqual(run(net, Settings(signal="moving")).events["x"][0].departure, 90)
        disrupted = run(net, scenario=Scenario((Delay("w", 1, 60),)))
        self.assertEqual(disrupted.events["x"][0].departure, 725 + 60 - 6)
        self.assertEqual(check_blocks(net, disrupted), 2)

    def test_signal_wait_moves_with_the_post(self):
        net = line([("A", 0), ("B", 600)], [("A", 30), ("B", 330)], tracks=2)
        net.spans = make_spans(
            net, {("A", "B"): Survey(("A", "B"), (850, 2400), (2400, 850), 0, "", "")}
        )
        x = run(net)
        self.assertEqual(x.events["x"][0].departure, 94)
        self.assertEqual(x.events["x"][0].signal_holds[0][0], 850)
        self.assertEqual(len(list(blocks(net, x))), 6)
        self.assertEqual(check_blocks(net, x), 6)
        self.assertEqual(run(net, Settings(blocks="uniform")).events["x"][0].departure, 159)
        moving = run(net, Settings(signal="moving"))
        self.assertEqual(list(blocks(net, moving)), [])
        self.assertEqual(moving.events, run(net, Settings(signal="moving", block_m=3000)).events)
