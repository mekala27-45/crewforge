import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from crewforge.improve.promotion_outcomes import promotion_outcome_report  # noqa: E402

RECORDS = [
    {"outcome": "kept"},
    {"outcome": "kept"},
    {"outcome": "rolled_back", "reason": "regression"},
    {"outcome": "pending"},
    {"outcome": "mystery"},
]


class PromotionOutcomeTests(unittest.TestCase):
    def test_outcome_counts(self):
        report = promotion_outcome_report(RECORDS)
        self.assertEqual(report.promotions, 5)
        self.assertEqual(report.kept, 2)
        self.assertEqual(report.rolled_back, 1)
        self.assertEqual(report.pending, 1)
        self.assertEqual(report.rollback_reasons, {"regression": 1})

    def test_keep_rate_over_decided(self):
        self.assertAlmostEqual(promotion_outcome_report(RECORDS).keep_rate, 2 / 3)

    def test_unknown_named(self):
        self.assertEqual(promotion_outcome_report(RECORDS).unknown_outcomes, ("mystery",))

    def test_no_decided(self):
        report = promotion_outcome_report([{"outcome": "pending"}])
        self.assertIsNone(report.keep_rate)

    def test_empty_ledger(self):
        report = promotion_outcome_report([])
        self.assertEqual(report.promotions, 0)


if __name__ == "__main__":
    unittest.main()
