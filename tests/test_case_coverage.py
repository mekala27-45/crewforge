import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from crewforge.improve.case_coverage import case_coverage_report  # noqa: E402

FAILURES = [{"root_cause": "timeout"}, {"root_cause": "timeout"},
            {"root_cause": "bad_tool"}]
CASES = [{"root_cause": "timeout"}, {"root_cause": "old_bug"}]


class CaseCoverageTests(unittest.TestCase):
    def test_uncovered_and_stale_named(self):
        report = case_coverage_report(FAILURES, CASES)
        self.assertEqual(report.uncovered_causes, ("bad_tool",))
        self.assertEqual(report.stale_case_causes, ("old_bug",))
        self.assertEqual(report.failures_by_cause["timeout"], 2)

    def test_coverage_share(self):
        self.assertAlmostEqual(case_coverage_report(FAILURES, CASES).coverage_share, 0.5)

    def test_full_coverage(self):
        report = case_coverage_report(FAILURES, FAILURES)
        self.assertEqual(report.uncovered_causes, ())
        self.assertEqual(report.coverage_share, 1.0)

    def test_no_failures(self):
        report = case_coverage_report([], CASES)
        self.assertIsNone(report.coverage_share)

    def test_markdown_counts(self):
        self.assertIn("Uncovered: 1",
                      case_coverage_report(FAILURES, CASES).to_markdown())


if __name__ == "__main__":
    unittest.main()
