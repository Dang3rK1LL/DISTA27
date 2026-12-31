"""Hand checks for the optional route-aware recovery calculation."""

import math
import unittest
from dataclasses import replace
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

from dista.model import PROFILES, Delay, Scenario, Settings, run
from dista.running import Road, envelope, orient, pieces, stop_to_stop
from scripts.line_data import hu_graph, infrastructure, speed_records
from scripts.slopes import read_interval, reconcile
from scripts.terrain import radius, sample, sustained_bend
from tests.test_model import line


class TerrainTests(unittest.TestCase):
    def test_graph_0055_can_be_interleaved(self):
        prefix = "<http://data.europa.eu/949/"
        row = (
            prefix
            + "track/42> "
            + prefix
            + 'maximumPermittedSpeed> "{}"^^<http://www.w3.org/2001/XMLSchema#integer> '
            + prefix
            + "graph/{}> ."
        )
        stream = BytesIO(
            (
                "\n".join(
                    [row.format(120, "0055"), row.format(60, "0074"), row.format(120, "0055")]
                )
            ).encode()
        )
        self.assertEqual(list(hu_graph(stream)), [("track/42", "maximumPermittedSpeed", "120")] * 2)
        with TemporaryDirectory() as folder:
            fixture = Path(folder) / "export-rinfkg.nq.gz"
            fixture.write_bytes(b"Wrong graph or incomplete transfer")
            with self.assertRaisesRegex(ValueError, "24899606"), infrastructure(fixture):
                pass

    def test_conflicting_columns_have_no_speed_or_grade(self):
        rows = [
            ("a", "uopid", "HU5501024"),
            ("b", "uopid", "HU5501032"),
            ("sectionOfLine/1", "opStart", "a"),
            ("sectionOfLine/1", "opEnd", "b"),
            ("sectionOfLine/1", "nationalLine", "l"),
            ("l", "lineId", "1"),
            ("sectionOfLine/1", "hasPart", "track/1"),
            ("track/1", "maximumPermittedSpeed", "120"),
            ("sectionOfLine/1", "hasPart", "track/2"),
            ("track/2", "maximumPermittedSpeed", "120"),
        ]
        self.assertEqual(speed_records(rows)[("1", ("01024", "01032"))][0], 120)
        self.assertFalse(speed_records(rows[:-1]))
        self.assertFalse(speed_records(rows[:-1] + [("track/2", "maximumPermittedSpeed", "60")]))
        self.assertIsNone(read_interval("339+04 339+04 - 7,0"))
        self.assertEqual(read_interval("502+52 517+63 8,0 -"), (50252, 51763, 8))
        self.assertEqual(read_interval("644+65 646+50 - 6,9"), (64465, 64650, -6.9))
        self.assertEqual(
            list(reconcile([(0, 110, 5, 1), (90, 140, -5, 2)])), [(0, 90, 5, 1), (110, 140, -5, 2)]
        )

    def test_inferred_times_move_and_only_public_calls_anchor_runs(self):
        n = line([("A", 0), ("B", 300), ("C", 600)])
        t = n.trains["w"]
        a, b, c = t.calls
        n.trains["w"] = replace(t, calls=(a, replace(b, published=False), c))
        n.roads["A", "B"] = Road(speed=60)
        trial = run(n, Settings(running="profile"))
        start, via, end = trial.trains["w"].calls
        self.assertEqual((start, end), (a, c))
        self.assertGreater(via.arrival, b.arrival)
        self.assertEqual(trial.events["w"][1].arrival, via.arrival)
        self.assertEqual(trial.events["w"][1].departure, via.departure)
        self.assertEqual(trial.terminal["w"], 0)
        self.assertEqual(run(n).events["w"][1].arrival, 300)

    def test_radius_and_a_single_turnout(self):
        def arc(m):
            return 500 * math.sin(m / 500), 500 * math.cos(m / 500)

        self.assertAlmostEqual(abs(radius(arc(0), arc(90), arc(215))), 500)
        self.assertEqual(abs(sustained_bend(arc, 250)), 500)
        self.assertEqual(sustained_bend(lambda m: (m, 0), 0), 0)
        self.assertEqual(sustained_bend(lambda m: (m, abs(m) * 0.1), 0), 0)

    def test_mismatch_discards_profile_only(self):
        path = {"points": [[47, 19], [47.01, 19]], "ends": [0, 0], "length": 1100}

        class Grid:
            def metres(self, lat, lon):
                return 120

        self.assertEqual(sample({**path, "length": 400}, Grid()), "length")
        self.assertEqual(sample({**path, "ends": [0, 255]}, Grid()), "endpoint")
        data = sample(path, Grid())
        self.assertEqual(set(data["heights"]), {120})
        self.assertFalse(any(data["radii"]))

    def test_sign_and_distance_are_conserved(self):
        road = Road(rise=9, fall=2, heights=(140, 180), slopes=((80, 430, 8, "a", ""),))
        self.assertEqual(orient(road, True), ((180, 140), (), 2, 9))
        f = list(pieces(600, road, False, 120))
        r = list(pieces(600, road, True, 120))
        self.assertEqual([x[2] for x in f], [-x[2] for x in r[::-1]])
        self.assertAlmostEqual(sum(d * g / 1000 for d, _, g in f), 2.8)
        self.assertEqual(f[-1][2], 0)  # neither interval peaks nor the DEM fill gaps

    def test_train_starts_and_stops_once_across_a_pass(self):
        # Accelerate at 0.5 m/s² for 100 m, then brake over the next 100 m.
        self.assertEqual(envelope([(100, 30, 0)] * 2, 0.5, 0.5), [0, 10, 0])
        n = line([("A", 0), ("B", 300), ("C", 600)])
        p = PROFILES["intercity"]
        through = sum(stop_to_stop(n, "ABC", p))
        self.assertLess(through, sum(stop_to_stop(n, "AB", p) + stop_to_stop(n, "BC", p)))
        n.roads["A", "B"] = Road(speed=80)
        self.assertGreater(sum(stop_to_stop(n, "ABC", p)), through)
        n.roads["A", "B"] = Road(radii=(400,) * 61)
        self.assertGreater(sum(stop_to_stop(n, "ABC", p)), through)

    def test_uphill_and_reverse(self):
        net = line([("A", 0), ("B", 300)])
        p = PROFILES["regional"]
        flat = stop_to_stop(net, "AB", p)
        net.roads["A", "B"] = Road(slopes=((0, 6000, 12, "", ""),))
        self.assertGreater(stop_to_stop(net, "AB", p), flat)
        self.assertLess(stop_to_stop(net, "BA", p), flat)

    def test_physical_floor_can_limit_recovery_without_delaying_a_punctual_train(self):
        net = line([("A", 0), ("B", 200)])
        net.roads["A", "B"] = Road(speed=60)
        case = Scenario((Delay("w", 0, 120),))
        mode = Settings(running="profile")
        self.assertEqual(run(net, mode).terminal["w"], 0)
        self.assertEqual(run(net, mode, case).terminal["w"], 120)
        self.assertEqual(run(net, replace(mode, running="timetable"), case).terminal["w"], 116)
        with self.assertRaises(ValueError):
            Settings(running="unbounded")
