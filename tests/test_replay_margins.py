import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from crewforge.improve.replay_margins import replay_margin_report  # noqa: E402

REPORTS = {
    "close": {"eligible": True, "mean_gain": 0.02, "token_change_ratio": 0.1,
              "regressions": [], "safety_failures": []},
    "strong": {"eligible": True, "mean_gain": 0.3, "token_change_ratio": -0.2,
               "regressions": [], "safety_failures": []},
    "weak": {"eligible": False, "mean_gain": -0.25, "regressions": [],
             "safety_failures": []},
    "unsafe": {"eligible": False, "mean_gain": 0.4, "regressions": [],
               "safety_failures": ["case-1"]},
}


class ReplayMarginTests(unittest.TestCase):
    def test_bands_assigned(self):
        report = replay_margin_report(REPORTS)
        self.assertEqual(report.by_band("near_threshold"), ("close",))
        self.assertEqual(report.by_band("clear_win"), ("strong",))
        self.assertEqual(report.by_band("clear_loss"), ("weak",))
        self.assertEqual(report.by_band("blocked"), ("unsafe",))

    def test_watch_first_is_near_threshold(self):
        self.assertEqual(replay_margin_report(REPORTS).watch_first, ("close",))

    def test_smallest_margin_first(self):
        report = replay_margin_report(REPORTS)
        self.assertEqual(report.margins[0].proposal_id, "close")

    def test_regressions_block_even_with_gain(self):
        report = replay_margin_report({
            "p": {"eligible": False, "mean_gain": 0.5, "regressions": ["c1"]}})
        self.assertEqual(report.by_band("blocked"), ("p",))

    def test_empty_reports(self):
        report = replay_margin_report({})
        self.assertEqual(report.margins, ())

    def test_bad_threshold_rejected(self):
        with self.assertRaises(ValueError):
            replay_margin_report({}, near_threshold_gain=-1)


if __name__ == "__main__":
    unittest.main()
