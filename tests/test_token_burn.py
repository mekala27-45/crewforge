import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from crewforge.improve.token_burn import token_burn_report  # noqa: E402

RUNS = [
    {"run_id": "a", "role": "planner", "tokens": 1000},
    {"run_id": "b", "role": "planner", "tokens": 3000},
    {"run_id": "c", "role": "coder", "tokens": 2000},
]


class TokenBurnTests(unittest.TestCase):
    def test_burn_shape(self):
        report = token_burn_report(RUNS)
        self.assertEqual(report.runs, 3)
        self.assertEqual(report.total_tokens, 6000)
        self.assertEqual(report.busiest_role, "planner")
        self.assertEqual(report.most_expensive[0], ("b", 3000))

    def test_median_and_per_kept(self):
        report = token_burn_report(RUNS)
        self.assertEqual(report.median_run_tokens, 2000.0)
        self.assertAlmostEqual(report.tokens_per_kept(2), 3000.0)
        self.assertIsNone(report.tokens_per_kept(0))

    def test_no_runs(self):
        report = token_burn_report([])
        self.assertEqual(report.runs, 0)
        self.assertIsNone(report.busiest_role)

    def test_bad_tokens_rejected(self):
        with self.assertRaises(ValueError):
            token_burn_report([{"tokens": -5}])

    def test_markdown_counts(self):
        self.assertIn("Total tokens: 6000", token_burn_report(RUNS).to_markdown())


if __name__ == "__main__":
    unittest.main()
