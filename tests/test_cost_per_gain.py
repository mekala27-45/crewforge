import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from crewforge.improve.cost_per_gain import cost_per_gain_report  # noqa: E402

VERDICTS = [
    {"proposal_id": "cheap", "eligible": True, "mean_gain": 0.1, "token_change": -200},
    {"proposal_id": "fair", "eligible": True, "mean_gain": 0.1, "token_change": 100},
    {"proposal_id": "pricey", "eligible": True, "mean_gain": 0.1, "token_change": 5000},
    {"proposal_id": "blocked", "eligible": False, "mean_gain": 0.5, "token_change": -900},
]


class CostPerGainTests(unittest.TestCase):
    def test_priced_cheapest_first(self):
        report = cost_per_gain_report(VERDICTS)
        self.assertEqual(report.eligible, 3)
        self.assertEqual(report.ineligible, 1)
        self.assertEqual(report.priced[0].proposal_id, "cheap")

    def test_saving_winners_named(self):
        self.assertEqual(cost_per_gain_report(VERDICTS).saving_winners, ("cheap",))

    def test_spend_heavy_flagged(self):
        self.assertIn("pricey", cost_per_gain_report(VERDICTS).spend_heavy)

    def test_zero_gain_unpriced(self):
        report = cost_per_gain_report(
            [{"proposal_id": "flat", "eligible": True, "mean_gain": 0, "token_change": 10}])
        self.assertIsNone(report.priced[0].tokens_per_gain)

    def test_empty_queue(self):
        report = cost_per_gain_report([])
        self.assertEqual(report.eligible, 0)
        self.assertEqual(report.spend_heavy, ())


if __name__ == "__main__":
    unittest.main()
