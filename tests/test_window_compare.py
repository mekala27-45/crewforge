import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from crewforge.improve.window_compare import window_compare_report  # noqa: E402

BEFORE = {"timeout": 10, "bad_tool": 4, "old_bug": 3}
AFTER = {"timeout": 6, "bad_tool": 6, "new_bug": 1}


class WindowCompareTests(unittest.TestCase):
    def test_movement_shape(self):
        report = window_compare_report(BEFORE, AFTER)
        self.assertEqual(report.before_failures, 17)
        self.assertEqual(report.after_failures, 13)
        self.assertEqual(report.direction, "improving")
        self.assertEqual(report.grown_causes, ("bad_tool",))
        self.assertEqual(report.shrunk_causes, ("timeout",))
        self.assertEqual(report.new_causes, ("new_bug",))
        self.assertEqual(report.resolved_causes, ("old_bug",))

    def test_change_share(self):
        report = window_compare_report(BEFORE, AFTER)
        self.assertAlmostEqual(report.change_share, -4 / 17)

    def test_flat_windows(self):
        report = window_compare_report({"a": 2}, {"a": 2})
        self.assertEqual(report.direction, "flat")

    def test_empty_before(self):
        report = window_compare_report({}, {"a": 1})
        self.assertIsNone(report.change_share)
        self.assertEqual(report.direction, "worsening")

    def test_bad_counts_rejected(self):
        with self.assertRaises(ValueError):
            window_compare_report({"a": -1}, {})


if __name__ == "__main__":
    unittest.main()
