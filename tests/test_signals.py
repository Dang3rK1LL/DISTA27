"""Check real signal intervals, simple timetables and rear clearance."""

import csv
import io
import json
import unittest
from dataclasses import asdict, replace
from itertools import pairwise

from dista.gtfs import DEFAULT_DATA
from dista.model import Delay, Scenario, Settings, run
from dista.occupancy import blocks, check_blocks
from dista.server import Lab
from dista.signals import (
    BlockChange,
    Span,
    Survey,
    clearance_times,
    make_spans,
    plan,
    required_time,
    surveys,
)
from tests.test_model import line


def lengths(bounds):
    return [b - a for a, b in pairwise(bounds)]


class LayoutTests(unittest.TestCase):
    def test_edit_one_span_and_remove_it(self):
        net = line(
            [("A", 0), ("B", 600), ("C", 1200)], [("A", 30), ("B", 330), ("C", 630)], tracks=2
        )
        original = run(net)
        edit = Scenario(layouts=(BlockChange("B", "A", [5400, 600]),))
        self.assertEqual(edit, Scenario.parse(json.loads(json.dumps(asdict(edit)))))
        trial = run(net, scenario=edit)
        legs = plan(net, "network", 1500, edit.layouts)
        self.assertEqual(legs["A", "B"].bounds, (0, 600, 6000))
        self.assertEqual(legs["B", "A"].bounds, (0, 5400, 6000))
        self.assertEqual(legs["B", "C"].bounds, (0, 1500, 3000, 4500, 6000))
        self.assertEqual(trial.events["x"][0].departure, 69)
        self.assertEqual(check_blocks(net, trial), 12)
        self.assertEqual(run(net).events, original.events)
        self.assertEqual(
            run(net, Settings(signal="moving"), edit).events,
            run(net, Settings(signal="moving")).events,
        )

    def test_edit_validation_and_station_limits(self):
        net = line([("A", 0), ("B", 600)])
        net.spans = (
            Span(
                ("A", "B"),
                (0, 6000),
                "posts",
                "",
                "",
                forward=(1500, 4000, 5000),
                reverse=(1000, 2000, 4500),
            ),
        )
        edit = BlockChange("A", "B", [1000, 2500])
        self.assertEqual(plan(net, "network", 1500, (edit,))["A", "B"].bounds, (1500, 2500, 5000))
        for edits in [
            (edit, edit),
            (BlockChange("A", "C", [3500]),),
            (BlockChange("A", "B", [6000]),),
        ]:
            with self.assertRaises(ValueError):
                run(net, scenario=Scenario(layouts=edits))
        for lengths in ([], [1000, 2500.0], [False, 3500], [0, 3500], [-100, 3600], "3500"):
            with self.assertRaises(ValueError):
                BlockChange("A", "B", lengths)

    def test_browser_and_ledger_use_dispatch_layout(self):
        net = line([("A", 0), ("B", 600), ("C", 1200)], tracks=2)
        lab = Lab(DEFAULT_DATA)
        lab.network = lambda day: (net, {"day": day})
        case = {
            "day": net.day,
            "span": 1,
            "scenario": {"layouts": [{"a": "A", "b": "B", "lengths": [600, 5400]}]},
        }
        first, second = lab.simulate(case)["spans"][:2]
        self.assertEqual(first["basis"], "custom")
        self.assertEqual(first["forward"], (0, 600, 6000))
        self.assertEqual(second["basis"], "estimate")
        self.assertEqual(
            lab.simulate(case, inspect=True)["movements"],
            [[1, 1, "w", 0, 69], [1, 2, "w", 60, 609]],
        )
        csv_text = lab.simulate(case, "blocks").decode("utf-8-sig")
        rows = list(csv.DictReader(io.StringIO(csv_text)))
        self.assertEqual([r["basis"] for r in rows], ["custom"] * 2 + ["estimate"] * 4)
        case["settings"] = {"signal": "moving"}
        self.assertFalse(lab.simulate(case, inspect=True)["movements"])
        with self.assertRaises(ValueError):
            lab.simulate({**case, "span": -1}, inspect=True)

    def test_station_limits_and_open_line(self):
        layouts = surveys(DEFAULT_DATA)
        budapest = layouts["Budapest-Keleti", "Kőbánya felső"]
        forward, reverse = budapest.offsets(4600)
        self.assertEqual(forward, (1812, 2639, 3308, 4049))
        self.assertEqual(lengths(reverse), [741, 669, 827])
        self.assertEqual(layouts["Budapest-Nyugati", "Rákosrendező"].offsets(3100)[0], (2311, 2744))
        open_line = layouts["Kaba", "Hajdúszoboszló"].offsets(13000)[0]
        self.assertEqual(lengths(open_line), [1606, 1930, 1910, 1920, 1920, 1606])
        self.assertGreater(len(layouts), 100)

    def test_opposite_directions_are_not_interleaved(self):
        record = surveys(DEFAULT_DATA)["Bicske", "Szárliget"]
        forward, reverse = record.offsets(11300)
        self.assertNotEqual(lengths(forward), lengths(reverse)[::-1])
        self.assertGreater(min(lengths(forward) + lengths(reverse)), 1000)
        self.assertIsNone(record.offsets(1000))

    def test_balaton_table_excludes_repeaters_and_uses_both_columns(self):
        records = surveys(DEFAULT_DATA)
        edge = records["Szabadbattyán", "Kiscséripuszta"]
        (out, back), marks = edge.layout(7000)
        self.assertEqual(marks[0], (77890, 79159, 80573, 82230, 83498))
        self.assertEqual(marks[1], (83498, 82254, 80598, 79184, 77890))
        self.assertEqual(lengths(out), [1269, 1414, 1657, 1268])
        self.assertEqual(lengths(back), [1244, 1656, 1414, 1294])
        # AIsm at 1102+50 repeats the signal at Siófok. It is not a block.
        pair = records["Szabadisóstó", "Siófok"]
        self.assertEqual(lengths(pair.offsets(5973)[0]), [1048])
        self.assertFalse(records["Kál-Kápolna", "Füzesabony"].mirrored)
        self.assertIn("GYSEV", records["Bajcsa forgalmi kitérő", "Murakeresztúr"].document)

    def test_published_positions_are_separate_from_map_offsets(self):
        records = surveys(DEFAULT_DATA)
        ((a, b), (published, back)) = records["Budapest-Déli", "Budapest-Kelenföld"].layout(4100)
        self.assertEqual(published, (1863, 2578, 3520))
        self.assertEqual(back, published[::-1])
        self.assertEqual(lengths(a), [715, 942])
        blocks, marks = records["Pestszentlőrinc", "Vecsés"].layout(4000)
        self.assertEqual(marks[0], (17082, 18674, 19994))
        self.assertEqual(lengths(blocks[0]), [1592, 1320])
        self.assertEqual(lengths(blocks[1]), [1320, 1592])
        self.assertEqual(lengths(b), [942, 715])
        for record in records.values():
            directions, posts = record.layout(100000)
            for bounds, positions in zip(directions, posts):
                self.assertEqual(len(bounds), len(positions))
                for length, (start, end) in zip(lengths(bounds), pairwise(positions)):
                    if start is not None and end is not None:
                        self.assertEqual(length, abs(end - start))
        falling = records["Mecsekalja-Cserkút", "Pécs"]
        dirs, posts = falling.layout(5900)
        self.assertEqual(posts[0], (10184, 9126, 7615, 6335))
        self.assertEqual(lengths(dirs[0]), [1058, 1511, 1280])

    def test_inferred_and_scenario_positions_are_unpublished(self):
        record = Survey(("A", "B"), (850, 2400), (2400, 850), None, "", "", True, (500, 4000))
        net = line([("A", 0), ("B", 600)])
        net.spans = make_spans(net, {record.names: record})
        span = net.spans[0]
        self.assertEqual(span.chainages, ((500, 850, 2400, 4000), (4000, None, None, 500)))
        self.assertEqual(net.audit["documented_directions"], 1)
        self.assertEqual(span.published("custom", (0, 100, 3500)), (500, None, 4000))
        self.assertEqual(span.published("uniform", (0, 3500), True), (4000, 500))
        _, points = replace(record, limits=None).layout(6000)
        self.assertEqual(points[0], (None, 850, 2400, None))
        self.assertEqual(points[1], (None,) * 4)
        scenario = Scenario(layouts=(BlockChange("A", "B", [600, 2900]),))
        from dista.occupancy import block_rows

        rows = list(block_rows(net, run(net, scenario=scenario)))
        self.assertEqual(
            [(r["start_chainage_m"], r["end_chainage_m"]) for r in rows],
            [(500, None), (None, 4000)],
        )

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
