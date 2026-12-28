import unittest

from dista.experiment import bootstrap, compare, study
from dista.model import Delay, Scenario, Settings, run
from tests.test_model import line


class ComparisonTests(unittest.TestCase):
    def setUp(self):
        self.net = line([("A", 0), ("B", 300)], [("B", 90), ("A", 390)])

    def test_baseline_is_not_attributed_to_shock(self):
        base = run(self.net)
        self.assertEqual(compare(base, base)["net_s"], 0)
        x = run(self.net, scenario=Scenario((Delay("w", 0, 360),)))
        stats = compare(base, x)
        self.assertEqual(stats["saved_s"], 225)
        self.assertEqual(stats["added_s"] - stats["saved_s"], stats["net_s"])
        self.assertTrue(stats["net_s"] < stats["terminal_s"])

    def test_pairing_and_reproducibility(self):
        args = (self.net, Settings(), "signal", 8, 201, 2)
        summary, rows = study(*args)
        self.assertEqual((summary, rows), study(*args))
        self.assertEqual(summary["ties"] + summary["a_lower"] + summary["b_lower"], 8)
        self.assertEqual(bootstrap([10, 10], 42), [10, 10])
        self.assertIsNone(bootstrap([10], 42))
        for row in rows:
            self.assertEqual(row["a_net_s"] - row["b_net_s"], row["a_minus_b_s"])
            self.assertEqual(len(row["trains"].split("|")), 2)
