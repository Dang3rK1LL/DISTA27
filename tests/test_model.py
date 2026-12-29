"""Tiny hand-checkable railways, followed by conservation on the real day."""

import unittest
from collections import defaultdict
from dataclasses import replace
from itertools import pairwise

from dista.gtfs import Call, Station, Train, load
from dista.model import PROFILES, Delay, Restriction, Scenario, Settings, headway, run
from dista.network import Link, Network, build, edge, passing_sections
from dista.occupancy import check_blocks


def line(*schedules, tracks=1):
    """Three 6 km links. A schedule is a sequence of station, time, optional dwell."""
    stations = {k: Station(k, 0, 0) for k in "ABCD"}
    links = {k: Link(6000, [], tracks=tracks) for k in pairwise(stations)}
    trains = {}
    for key, times in zip("wxyz", schedules):
        calls = tuple(Call(s, t, t + (d[0] if d else 0)) for s, t, *d in times)
        trains[key] = Train(key, key, "", "regional", "", calls)
    return Network("sample", "", stations, trains, links, {})


class EngineTests(unittest.TestCase):
    def test_passenger_halt_is_not_a_passing_loop(self):
        net = line([("A", 0), ("B", 300, 180), ("C", 780)], [("C", 30), ("B", 330), ("A", 630)])
        net.stations["B"] = Station("B", 0, 0, meeting="halt")
        passing_sections(net)
        self.assertEqual(run(net).events["x"][0].departure, 810)
        x = run(net, scenario=Scenario((Delay("w", 1, 120),)))
        self.assertEqual(x.events["x"][0].departure, 780 + 120 - 6 + 30)
        self.assertEqual(x.events["x"][0].cause, "section")
        self.assertEqual(run(net, Settings(tracks="double")).events["x"][0].departure, 30)

    def test_release_in_both_directions(self):
        net = line([("A", 0), ("B", 300)], [("B", 90), ("A", 390)])
        trial = run(net)
        self.assertEqual(trial.events["x"][0].departure, 330)
        self.assertEqual(trial.events["x"][0].blocker, "w")
        self.assertEqual(trial.terminal["x"], 234)
        self.assertEqual(run(net, Settings(tracks="double")).terminal["x"], 0)

    def test_recovery_and_no_cap(self):
        net = line([("A", 0), ("B", 300, 120), ("C", 720)])
        x = run(net, Settings(recovery_pct=5), Scenario((Delay("w", 0, 3600),)))
        self.assertEqual(x.terminal["w"], 3600 - 15 - 60 - 15)
        self.assertEqual(x.events["w"][1].recovered, 75)
        self.assertEqual(run(net, scenario=Scenario((Delay("w", 0, 10),))).terminal["w"], 0)

    def test_following_and_catch_up(self):
        net = line([("A", 0), ("B", 600)], [("A", 30), ("B", 330)])
        x = run(net, Settings(recovery_pct=0))
        # The leader moves at 10 m/s. Its rear clears 1,500 m after
        # (1,500 + 90) / 10 = 159 s. The faster train waits at three posts.
        self.assertEqual(x.events["x"][0].departure, 159)
        self.assertEqual(x.events["x"][1].arrival, 684)
        self.assertEqual(x.events["x"][0].approach, 225)
        self.assertEqual(
            x.events["x"][0].signal_holds, ((1500, 234, 309), (3000, 384, 459), (4500, 534, 609))
        )
        self.assertEqual(run(net, Settings(signal="moving")).events["x"][1].arrival, 660)

    def test_closure_prevents_overlap_even_for_in_flight_train(self):
        net = line([("A", 100), ("B", 400)], [("B", 500), ("A", 800)])
        scenario = Scenario(
            restrictions=(Restriction("B", "A", 300, 700), Restriction("A", "B", 650, 900))
        )
        x = run(net, scenario=scenario)
        self.assertEqual(x.events["w"][0].departure, 900)
        self.assertEqual(x.events["w"][0].cause, "closure")
        self.assertGreaterEqual(x.events["x"][0].departure, x.events["w"][1].arrival + 30)

    def test_restrictions_and_event_order(self):
        net = line([("A", 100), ("B", 400)], [("A", 200), ("B", 500)])
        x = run(net, scenario=Scenario((Delay("w", 0, 200),), (Restriction("A", "B", 0, 250, 36),)))
        self.assertEqual(x.events["x"][0].speed_loss, 300)
        self.assertEqual(x.events["w"][0].ahead, "x")
        self.assertEqual(x.terminal["x"], 300)

    def test_planned_pass(self):
        n = line([("A", 0), ("B", 300), ("C", 600)], [("B", 270), ("C", 750)])
        t = n.trains["w"]
        n.trains["w"] = replace(
            t, calls=(t.calls[0], replace(t.calls[1], published=False), t.calls[2])
        )
        self.assertEqual(run(n).terminal["w"], 0)
        self.assertGreater(run(n, Settings(dispatch="ready")).terminal["w"], 0)
        with self.assertRaises(ValueError):
            run(n, scenario=Scenario((Delay("w", 1, 120),)))

    def test_validation(self):
        n = line([("A", 0), ("B", 300)])
        for d in (Delay("z", 0, 1), Delay("w", 1, 1), Delay("w", 0, -5)):
            with self.assertRaises(ValueError):
                run(n, scenario=Scenario((d,)))
        with self.assertRaises(ValueError):
            Settings(signal="bad")
        with self.assertRaises(ValueError):
            Settings(recovery_pct=True)


class FullDayTests(unittest.TestCase):
    def test_separation_and_accounting(self):
        n = build(load())
        scenario = Scenario((Delay("31236520_2138.", 0, 600),))
        for mode in ("fixed", "moving", "sample"):
            s = Settings(signal=mode) if mode != "sample" else Settings(traffic="sample")
            x = run(n, s, scenario)
            if s.signal == "fixed":
                self.assertGreater(check_blocks(n, x), 100000)
            self.assertEqual(set(x.terminal), set(n.trains))
            moves = defaultdict(list)
            bookings = defaultdict(list)
            for k, t in n.trains.items():
                events = x.events[k]
                self.assertEqual(len(events), len(t.calls))
                balance = sum(
                    e.primary
                    + e.background
                    + e.incident
                    + e.stop_loss
                    + e.wait
                    + e.approach
                    + e.speed_loss
                    - e.recovered
                    for e in events
                )
                self.assertEqual(balance, x.terminal[k])
                for i, (a, b) in enumerate(pairwise(t.calls)):
                    p, q = events[i : i + 2]
                    self.assertGreaterEqual(p.departure, max(p.arrival, a.departure))
                    self.assertGreaterEqual(q.arrival, b.arrival)
                    self.assertGreater(q.arrival, p.departure)
                    moves[edge(a.station, b.station)].append(
                        (p.departure, q.arrival, a.station, t.profile, b.arrival - a.departure)
                    )
                    link = n.links[edge(a.station, b.station)]
                    if link.section:
                        if (
                            not i
                            or n.links[edge(t.calls[i - 1].station, a.station)].section
                            != link.section
                        ):
                            begin = (p.departure, a.station)
                        if (
                            i + 2 == len(t.calls)
                            or n.links[edge(b.station, t.calls[i + 2].station)].section
                            != link.section
                        ):
                            bookings[link.section].append((*begin, q.arrival, link.following))
            for entries in bookings.values():
                for (_, u, end, following), (start, v, _, _) in pairwise(sorted(entries)):
                    if u != v or not following:
                        self.assertGreaterEqual(start, end + s.release_s)
            for key, entries in moves.items():
                link = n.links[key]
                previous = {}
                for start, end, station, profile, duration in sorted(entries):
                    for direction, (old_start, old_end, length) in previous.items():
                        if station == direction:
                            p = PROFILES[profile]
                            speed = min(p.speed / 3.6, max(8.33, link.length / duration))
                            gap = headway(p, length, speed, s)
                            self.assertGreaterEqual(start - old_start, gap)
                            self.assertGreaterEqual(end - old_end, gap)
                        elif link.tracks == 1:
                            self.assertGreaterEqual(start - old_end, s.release_s)
                    previous[station] = (start, end, PROFILES[profile].length)
