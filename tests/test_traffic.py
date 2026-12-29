"""Exogenous delays, calendar matching and holdout scoring on tiny cases."""

import unittest
from dataclasses import replace

from dista.experiment import compare, event_rows
from dista.model import Delay, Scenario, Settings, run
from dista.traffic import Traffic, cohort, sample
from scripts.observations import TRUNCATED, difference, match
from scripts.validate import scores
from tests.test_model import line


class TrafficTests(unittest.TestCase):
    def test_intermediate_hold_does_not_change_departure_at_origin(self):
        net = line([("A", 0), ("B", 300, 60), ("C", 660)])
        trial = run(net, background={"w": Traffic(leg=1, incident=180, at_stop=True)})
        first, stop, end = trial.events["w"]
        self.assertEqual((first.departure, stop.arrival, stop.departure), (0, 300, 540))
        self.assertEqual((stop.stop_loss, stop.incident), (180, 0))
        self.assertEqual(end.arrival, 834)
        with self.assertRaises(ValueError):
            run(net, background={"w": Traffic(leg=0, incident=60, at_stop=True)})

    def test_running_loss_holds_opposing_train(self):
        net = line([("A", 0), ("B", 300)], [("B", 400), ("A", 700)])
        case = {"w": Traffic(origin=20, leg=0, incident=150)}
        settings = Settings(recovery_pct=0)
        base = run(net, settings, background=case)
        self.assertEqual(base.events["w"][0].departure, 20)
        self.assertEqual(base.terminal, {"w": 170, "x": 100})
        self.assertEqual(base.events["x"][0].blocker, "w")
        test = run(net, settings, Scenario((Delay("w", 0, 40),)), background=case)
        self.assertEqual(compare(base, test)["net_s"], 80)
        row = next(event_rows(net, test, base))
        self.assertEqual((row["primary_s"], row["background_s"], row["incident_s"]), (40, 20, 150))
        with self.assertRaises(ValueError):
            compare(run(net, settings), test)

    def test_same_seed_same_traffic_in_both_modes(self):
        net = line([("A", 0), ("B", 300)], [("B", 450), ("A", 750)])
        settings = Settings(traffic="sample", traffic_seed=16)
        a = run(net, settings)
        b = run(net, replace(settings, signal="moving"))
        self.assertEqual(a.background, b.background)
        self.assertEqual(sample(net, 16), a.background)
        self.assertTrue(any(sample(net, seed) != a.background for seed in range(10)))
        with self.assertRaises(ValueError):
            run(net, settings, background={"w": Traffic(10)})
        with self.assertRaises(ValueError):
            Settings(traffic_seed=-1)
        self.assertEqual(cohort("intercity", 25), "intercity.medium")

    def test_signed_clock_wrap(self):
        self.assertEqual(difference(4, 1438), 360)
        self.assertEqual(difference(1438, 4), -360)
        self.assertIsNone(difference(None, 800))
        for short, full in TRUNCATED.items():
            self.assertEqual(short, full[:30])

    def test_unique_schedule_and_no_leakage(self):
        net = line([("A", 0), ("B", 300), ("C", 600)])

        def record(place, scheduled, actual, kind):
            return {
                "Allomas": place,
                "Tipus": kind,
                "Menetrend.szerint": scheduled,
                "Menetrend.szerint.1": scheduled,
                "Tenyleges": actual,
                "Tenyleges.1": actual,
            }

        calls = [
            record("A", 0, 2, "InduloAllomas"),
            record("B", 5, 5, "KozbensoAllomas"),
            record("C", 10, 11, "VegAllomas"),
        ]
        self.assertEqual(match(net, {4: calls})[0], {"w": (120, 60)})
        self.assertFalse(match(net, {4: calls, 6: calls})[0])
        calls[-1]["Tenyleges"] = None
        self.assertEqual(match(net, {4: calls})[0], {"w": (120, None)})
        calls[1]["Menetrend.szerint"] = 6
        self.assertFalse(match(net, {4: calls})[0])

    def test_distribution_and_individual_error_are_different(self):
        result = scores([0, 300, 360], [360, 300, 0])
        self.assertEqual(result["distribution_error_s"], 0)
        self.assertEqual(result["mae_s"], 240)
        self.assertAlmostEqual(result["over_5m_pct"], 100 / 3)
