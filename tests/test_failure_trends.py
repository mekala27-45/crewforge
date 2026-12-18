import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from crewforge.improve.failure_trends import failure_trend_report  # noqa: E402


def failure(cause, role, tokens=100):
    return {"failure_id": "f", "root_cause": cause, "role": role,
            "tokens": tokens, "detail": "private detail"}


class FailureTrendTests(unittest.TestCase):
    def test_dominant_cause_share_and_margin(self):
        report = failure_trend_report([
            failure("timeout", "builder"), failure("timeout", "tester"),
            failure("timeout", "builder"), failure("bad_args", "builder"),
        ])
        self.assertEqual(report.dominant_cause, "timeout")
        self.assertEqual(report.dominant_share, 0.75)
        self.assertEqual(report.dominant_margin, 2)
        self.assertEqual(report.matrix["timeout"]["builder"], 2)

    def test_tokens_by_cause(self):
        report = failure_trend_report([
            failure("timeout", "builder", 300), failure("bad_args", "builder", 50)])
        self.assertEqual(report.total_tokens, 350)
        self.assertEqual(report.tokens_by_cause["timeout"], 300)

    def test_detail_stays_out(self):
        report = failure_trend_report([failure("timeout", "builder")])
        self.assertNotIn("private detail", str(report.to_dict()))

    def test_missing_fields_read_unknown(self):
        report = failure_trend_report([{}])
        self.assertEqual(report.by_cause, {"unknown": 1})

    def test_empty_set(self):
        report = failure_trend_report([])
        self.assertIsNone(report.dominant_cause)
        self.assertIsNone(report.dominant_share)

    def test_negative_tokens_clamped(self):
        report = failure_trend_report([failure("timeout", "builder", -5)])
        self.assertEqual(report.total_tokens, 0)


if __name__ == "__main__":
    unittest.main()
