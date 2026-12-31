import unittest
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

from dista.gtfs import Call, Station, Timetable, Train, load, seconds, services
from dista.network import build


class CalendarTests(unittest.TestCase):
    def test_calendar_exceptions_and_dates(self):
        with TemporaryDirectory() as d:
            folder = Path(d)
            (folder / "calendar.txt").write_text(
                "service_id,monday,start_date,end_date\n"
                "A,1,20260101,20261231\nB,1,20250101,20251231\nC,0,20260101,20261231\n"
            )
            f = folder / "calendar_dates.txt"
            f.write_text("service_id,date,exception_type\nA,20260105,2\nX,20260105,1\n")
            self.assertEqual(services(folder, date(2026, 1, 5)), {"X"})
            self.assertEqual(services(folder, date(2026, 1, 12)), {"A"})
            (folder / "calendar.txt").unlink()
            self.assertEqual(services(folder, date(2026, 1, 5)), {"X"})

    def test_service_clock(self):
        self.assertEqual(seconds("00:00:00"), 0)
        self.assertEqual(seconds("36:50:00"), 132600)
        with self.assertRaises(ValueError):
            seconds("12:60:00")

    def test_expansion_does_not_invent_public_calls(self):
        stops = {k: Station(k, 47, 19 + i / 10) for i, k in enumerate("ABC")}

        def train(key, names):
            calls = tuple(Call(k, i * 600, i * 600) for i, k in enumerate(names))
            return Train(key, key, "", "regional", "", calls)

        trains = {k: train(k, k) for k in ("ABC", "AC", "CA")}
        net = build(Timetable("", "", stops, trains, {}, {"calls": 7}))
        self.assertEqual(len(net.links), 2)
        for k in ("AC", "CA"):
            self.assertEqual(net.trains[k].calls[1], Call("B", 300, 300, False))
        self.assertEqual(net.trains["ABC"], trains["ABC"])


class SnapshotTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.table = load()
        cls.network = build(cls.table)

    def test_real_day(self):
        a = self.network.audit
        self.assertEqual((a["trains"], a["stations"], a["calls"]), (3517, 1089, 42341))
        self.assertEqual(a["operators"], {"MÁV": 3178, "GYSEV": 324, "Gyermekvasút": 15})
        self.assertEqual(a["meeting"], {"halt": 512, "meet": 494, "unknown": 34, "no_meet": 49})
        self.assertEqual(a["links"], 1182)
        self.assertEqual(a["extra_points"], 51)
        self.assertEqual(a["tariff_links"], 855)
        self.assertEqual(sum(a["one_call"].values()), 51)
        self.assertEqual(a["excluded"]["fewer_than_two_calls"], 51)
        self.assertEqual(a["after_midnight"], 55)
        self.assertGreater(a["passes"], 14000)
        with self.assertRaisesRegex(ValueError, "No scheduled"):
            load("2030-01-01")

    def test_call_conservation(self):
        for key, train in self.network.trains.items():
            published = tuple(c for c in train.calls if c.published)
            self.assertEqual(published, self.table.trains[key].calls)
            self.assertTrue(
                all(a.departure < b.arrival for a, b in zip(train.calls, train.calls[1:]))
            )

    def test_infrastructure(self):
        stops = {s.name: s for s in self.network.stations.values()}
        self.assertEqual(stops["Fót"].meeting, "meet")
        self.assertEqual(stops["Alagimajor"].meeting, "halt")
        self.assertEqual(stops["Őrbottyán"].spacing, "station")
        self.assertEqual(stops["Győr"].meeting, "meet")
        self.assertEqual(stops["Komoró"].meeting, "meet")
        self.assertEqual(stops["Ligettanya"].meeting, "no_meet")
        self.assertEqual(stops["Máriahullámtelep"].meeting, "halt")
        section = next(s for s in self.network.spans if "3614" in s.nodes)
        self.assertEqual((section.nodes[0], section.nodes[-1]), ("3613", "3615"))
        self.assertEqual(section.chainages[0], (164690, 166005, 167953, 169772, 171098))

    def test_real_route_evidence(self):
        net = self.network
        self.assertEqual(net.roads["3644", "3645"].speed, 140)
        other = net.roads["3653", "3654"]
        self.assertEqual(other.rinf_speed, 0)  # code pair on another line
        self.assertEqual(other.speed, 160)  # VPE 10B 2.3.1 p. 1, Tata–Hegyeshalom
        self.assertIn("Tata", other.speed_source)
        gardony = net.roads["835", "836"]
        self.assertEqual(gardony.era_record, "24899606")
        self.assertTrue(
            all(
                road.era_record == "24899606" if road.rinf_speed else not road.era_record
                for road in net.roads.values()
            )
        )
        self.assertEqual((gardony.line_speed, gardony.rinf_speed, gardony.speed), (160, 120, 120))
        self.assertEqual(net.roads["152451", "152455"].speed, 50)
        self.assertEqual(net.roads["2002", "2003"].speed, 20)
        self.assertEqual(net.roads["988", "990"].speed, 25)
        self.assertEqual(net.roads["1823", "945"].speed, 40)
        one = [s for s in net.spans if s.nodes[0] == "3644" and s.nodes[-1] == "3646"][0]
        self.assertEqual(one.basis, "posts")
        self.assertIn(
            (50252 - 48610 + one.forward[0], 51763 - 48610 + one.forward[0], 8.0),
            [s[:3] for s in net.roads["3644", "3645"].slopes],
        )
        self.assertIn(7.3, [s[2] for s in net.roads["828", "vpe-40717"].slopes])
        self.assertLess(net.roads["3642", "3643"].heights[-1], net.roads["3642", "3643"].heights[0])
        self.assertTrue(any(net.roads["3642", "3643"].radii))

    def test_published_counts_beat_diagram_and_timetable_inference(self):
        counts = {
            frozenset((self.network.stations[a].name, self.network.stations[b].name)): link
            for (a, b), link in self.network.links.items()
        }
        cases = [
            ("Sárosd", "Nagylók", 1, 4),
            ("Vásárosdombó", "Sásd", 1, 4),
            ("Szerencs", "Mezőzombor", 2, 5),
            ("Sóstó", "Sóstóhegy", 2, 6),
            ("Budapest-Keleti", "Kőbánya felső", 3, 5),
        ]
        for a, b, tracks, page in cases:
            with self.subTest(a=a, b=b):
                link = counts[frozenset((a, b))]
                self.assertEqual(link.basis, "register")
                self.assertEqual(link.track_source, f"VPE 2.3.1 p. {page}")
                self.assertEqual(link.documented_tracks, tracks)
                self.assertEqual(link.tracks, min(tracks, 2))
        self.assertGreater(self.network.audit["capacity"]["register"], 1100)

    def test_separate_approaches_at_shared_passenger_halt(self):
        n = self.network
        approaches = [s for s in n.spans if "824" in s.nodes]
        self.assertEqual(len(approaches), 2)
        self.assertEqual({s.basis for s in approaches}, {"posts"})
        self.assertEqual(
            {s.nodes for s in approaches},
            {("3640", "823", "824", "65402", "vpe-03137"), ("3640", "824", "239")},
        )
        for t in n.trains.values():
            path = [c.station for c in t.calls]
            if "239" in path and "824" in path:
                self.assertNotIn("823", path)
        self.assertEqual(n.links["242", "vpe-40717"].tracks, 2)
        self.assertEqual(n.links["828", "vpe-40717"].tracks, 1)
        self.assertEqual(n.links["243", "vpe-03153"].tracks, 1)
        self.assertEqual(n.links["1710", "vpe-42135"].line, "80V")

    def test_passing_points_and_distances(self):
        n = self.network
        links = {
            frozenset((n.stations[a].name, n.stations[b].name)): link
            for (a, b), link in n.links.items()
        }

        def between(a, b):
            return links[frozenset((a, b))]

        self.assertEqual(between("Újpest", "Aquincum").tracks, 1)
        self.assertEqual(between("Aquincum", "Óbuda").tracks, 2)
        self.assertEqual(between("Őrhegy A elágazás", "Őrhegy B elágazás").tracks, 2)
        self.assertEqual(between("Szabadságliget", "Őrhegy A elágazás").tracks, 1)
        self.assertEqual(between("Őrhegy B elágazás", "Klotildliget").tracks, 1)
        self.assertEqual(between("Szeged-Rendező", "Szeged-Rókus").length, 4600)
        self.assertEqual(between("Ercsi", "Ercsi elágazás").line, "40E")
        self.assertEqual(between("Angyalföld", "Újpest").tracks, 2)
        self.assertEqual(between("Vörs", "Sávoly").length, 6200)
        self.assertEqual(between("Sávoly", "Zalakomár").length, 9800)
        self.assertEqual(between("Bánrévei Vízmű", "Center").line, "92A")
        passing = [c for t in n.trains.values() for c in t.calls if c.station.startswith("vpe-")]
        self.assertTrue(passing)
        self.assertTrue(all(not c.published for c in passing))
        self.assertTrue(
            all(
                n.stations[c.station].meeting == "meet"
                or n.stations[c.station].spacing == "junction"
                for c in passing
            )
        )
        self.assertEqual(between("Baktó elágazás", "Algyő").tracks, 1)
        self.assertEqual(between("Sártó elágazás", "Kopáncs").tracks, 2)
        on_bridge = {
            t.profile
            for t in n.trains.values()
            for a, b in zip(t.calls, t.calls[1:])
            if {n.stations[a.station].name, n.stations[b.station].name}
            == {"Algyő", "Sártó elágazás"}
        }
        self.assertIn("tram-train", on_bridge)
        self.assertGreater(len(on_bridge), 1)

    def test_summer_trains_share_the_regular_line(self):
        for day, trip, via, avoid in [
            ("2026-07-18", "28749926_2855.", "Dombóvár elágazás", "Dombóvár"),
            ("2026-06-01", "28392715_2052.", "Révfülöp", "Keszthely"),
        ]:
            net = build(load(day))
            names = [net.stations[c.station].name for c in net.trains[trip].calls]
            self.assertIn(via, names)
            self.assertNotIn(avoid, names)

    def test_december_passing_loop_not_in_gtfs(self):
        from dista.model import run

        n = build(load("2025-12-01"))
        train = n.trains["25558057_2001."]
        self.assertEqual(n.stations[train.calls[1].station].name, "Mátéházapuszta")
        self.assertLess(run(n).terminal[train.id], 300)

    def test_shared_main_lines(self):
        n = self.network
        names = {k: s.name for k, s in n.stations.items()}
        paths = [[names[c.station] for c in t.calls] for t in n.trains.values()]
        self.assertTrue(
            any("Monor" in p and "Debrecen" in p and p[0] == "Budapest-Nyugati" for p in paths)
        )
        self.assertFalse(
            any({names[u], names[v]} == {"Budapest-Keleti", "Gödöllő"} for u, v in n.links)
        )
        self.assertTrue(
            any(len(t.calls) > 2 and t.calls[0].departure == 25200 for t in n.trains.values())
        )
