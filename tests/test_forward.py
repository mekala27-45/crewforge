import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from crewforge.improve import WindowStats, forward_validate

BASELINE = WindowStats(runs=200, failures=20, tokens=200_000)


class ForwardValidationTests(unittest.TestCase):
    def test_keep_when_live_improves(self):
        report = forward_validate(BASELINE, WindowStats(200, 12, 210_000))
        self.assertEqual(report.recommendation, "keep")

    def test_watch_when_too_few_live_runs(self):
        report = forward_validate(BASELINE, WindowStats(10, 5, 10_000))
        self.assertEqual(report.recommendation, "watch")

    def test_rollback_when_failure_rate_clearly_worse(self):
        report = forward_validate(BASELINE, WindowStats(200, 60, 200_000))
        self.assertEqual(report.recommendation, "rollback")
        self.assertGreater(report.live_interval[0], 0.12)

    def test_watch_when_worse_but_interval_overlaps(self):
        report = forward_validate(BASELINE, WindowStats(40, 7, 40_000))
        self.assertEqual(report.recommendation, "watch")

    def test_rollback_on_token_blowup_without_gain(self):
        report = forward_validate(BASELINE, WindowStats(200, 20, 400_000))
        self.assertEqual(report.recommendation, "rollback")
        self.assertAlmostEqual(report.token_change_ratio, 1.0)

    def test_keep_when_token_rise_buys_fewer_failures(self):
        report = forward_validate(BASELINE, WindowStats(200, 8, 400_000))
        self.assertEqual(report.recommendation, "keep")

    def test_invalid_windows_rejected(self):
        with self.assertRaises(ValueError):
            WindowStats(runs=10, failures=11)
        with self.assertRaises(ValueError):
            forward_validate(WindowStats(0, 0), WindowStats(50, 1))

    def test_report_dict_rounds_values(self):
        payload = forward_validate(BASELINE, WindowStats(200, 12, 210_000)).to_dict()
        self.assertEqual(payload["baseline_failure_rate"], 0.1)
        self.assertEqual(payload["live_failure_rate"], 0.06)
        self.assertEqual(len(payload["live_interval"]), 2)


if __name__ == "__main__":
    unittest.main()
