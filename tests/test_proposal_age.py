import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from crewforge.improve.proposal_age import proposal_age_report  # noqa: E402

NOW = 1_800_000_000.0
DAY = 86_400.0
PROPOSALS = [
    {"proposal_id": "fresh", "state": "open", "created_at": NOW - 2 * DAY},
    {"proposal_id": "stale", "state": "open", "created_at": NOW - 40 * DAY},
    {"proposal_id": "done", "state": "merged", "created_at": NOW - 90 * DAY},
    {"proposal_id": "undated", "state": "open"},
]


class ProposalAgeTests(unittest.TestCase):
    def test_open_only_and_stale_named(self):
        report = proposal_age_report(PROPOSALS, now=NOW, window_days=14)
        self.assertEqual(report.open_proposals, 3)
        self.assertEqual(report.stale, ("stale",))
        self.assertEqual(report.undated, 1)

    def test_oldest_first(self):
        report = proposal_age_report(PROPOSALS, now=NOW)
        self.assertEqual(report.oldest[0][0], "stale")

    def test_median_age(self):
        report = proposal_age_report(PROPOSALS, now=NOW)
        self.assertAlmostEqual(report.median_age_days, 21.0)

    def test_empty_queue(self):
        report = proposal_age_report([], now=NOW)
        self.assertEqual(report.open_proposals, 0)
        self.assertIsNone(report.stale_share)

    def test_bad_window_rejected(self):
        with self.assertRaises(ValueError):
            proposal_age_report([], now=NOW, window_days=0)


if __name__ == "__main__":
    unittest.main()
