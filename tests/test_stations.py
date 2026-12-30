"""Check that a documented station limit and a documented block are distinct."""

import csv
import io
import json
import tempfile
import unittest
from pathlib import Path

from dista.model import Settings, run
from dista.occupancy import check_blocks
from dista.signals import make_spans
from dista.stations import export_signals, register, station_limits
from tests.test_model import line


class StationTests(unittest.TestCase):
    def setUp(self):
        cache = tempfile.TemporaryDirectory()
        self.addCleanup(cache.cleanup)
        self.folder = folder = Path(cache.name)
        self.net = line([("A", 0), ("B", 600)], [("A", 60), ("B", 660)], tracks=2)
        link = self.net.links["A", "B"]
        link.line, link.spacing = "9", "station"
        doc = dict(
            url="https://example.org/a.pdf", operator="Sample", sha256="d" * 64, edition="test"
        )
        (folder / "station_sources.json").write_text(json.dumps({"a": doc}))
        (folder / "station_signals.csv").write_text(
            "stop_id,station,kind,code,chainage_m,track,side,source,page\n"
            "A,A,entry,C,2500,left,right,a,8\n"
            "A,A,exit,K2,2100,II,right,a,8\n"
            "B,B,limit,,6500,,,a,13\n"
        )
        (folder / "station_sections.csv").write_text(
            "line,from_id,from_code,from_m,to_id,to_code,to_m\n9,A,C,2500,B,,6500\n"
        )

    def attach(self):
        n = self.net
        n.spans = make_spans(n, station_limits(n, self.folder))
        return n.spans[0]

    def test_station_spacing(self):
        # Open line 6,500 - 2,500 = 4,000 m, centred on a 6,000 m model link.
        span = self.attach()
        self.assertEqual(span.boundaries("network", 1500)[0], (1000, 5000))
        self.assertEqual(span.published("station", span.forward), (2500, 6500))
        self.assertEqual(self.net.audit["documented_directions"], 2)
        self.assertEqual(span.references[1][1], "https://example.org/a.pdf#page=13")
        # At 10 m/s the leader's rear reaches 5,000 m at t=509. The
        # follower reaches 1,000 m at t=160 and waits for those 349 s.
        result = run(self.net, Settings(recovery_pct=0))
        self.assertEqual(result.events["x"][0].signal_holds, ((1000, 160, 509),))
        self.assertEqual(check_blocks(self.net, result), 2)
        self.assertFalse(run(self.net, Settings(signal="moving")).events["x"][0].signal_holds)

    def test_only_ends_known(self):
        self.net.links["A", "B"].spacing = "automatic"
        span = self.attach()
        points = span.boundaries("network", 1500)[0]
        self.assertEqual(points, (1000, 2333, 3667, 5000))
        self.assertEqual(span.published("estimate", points), (2500, None, None, 6500))
        self.assertEqual(span.boundaries("uniform", 3000)[0], (1000, 4000, 5000))
        self.assertEqual(self.net.audit["documented_directions"], 0)
        self.assertEqual(self.net.audit["limited_spans"], 1)

    def test_guard_against_wrong_id_name_line_and_role(self):
        self.net.links["A", "B"].line = "10"
        self.assertFalse(self.attach().chainages)
        self.net.links["A", "B"].line = "9"
        file = self.folder / "station_signals.csv"
        text = file.read_text()
        file.write_text(text.replace("B,B,", "B,Elsewhere,"))
        self.assertFalse(self.attach().chainages)
        self.assertNotIn("B", self.net.signals)
        file.write_text(text.replace("entry,C", "exit,C"))
        with self.assertRaisesRegex(ValueError, "Missing station limit"):
            self.attach()
        file.write_text(text + text.splitlines()[1])
        with self.assertRaisesRegex(ValueError, "duplicate"):
            register(self.folder)

    def test_track_and_mast_are_independent(self):
        self.attach()
        out = io.StringIO()
        export_signals(out, self.net)
        row = next(csv.DictReader(io.StringIO(out.getvalue())))
        self.assertEqual((row["track"], row["mast_side"]), ("left", "right"))
        self.assertEqual(row["document"], "https://example.org/a.pdf#page=8")
        self.assertEqual(row["sha256"], "d" * 64)
