import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from crewforge.improve.queue_health import queue_health  # noqa: E402


def proposal(pid, status="proposed", risk="low", failures=0, transitions=0):
    return {
        "proposal_id": pid, "status": status, "risk": risk,
        "description": "private description",
        "failure_ids": [f"f{i}" for i in range(failures)],
        "history": [{"from": "a", "to": "b"}] * transitions,
    }


class QueueHealthTests(unittest.TestCase):
    def test_counts_by_status_and_risk(self):
        report = queue_health([
            proposal("p1"), proposal("p2", status="promoted", risk="high"),
            proposal("p3", status="rejected"),
        ])
        self.assertEqual(report.total, 3)
        self.assertEqual(report.open_count, 1)
        self.assertEqual(report.terminal_count, 2)
        self.assertEqual(report.by_risk["high"], 1)

    def test_triage_orders_by_priority(self):
        report = queue_health([
            proposal("low", risk="low", failures=0),
            proposal("hot", risk="high", failures=5),
            proposal("mid", risk="medium", failures=1),
        ])
        self.assertEqual([e.proposal_id for e in report.triage],
                         ["hot", "mid", "low"])
        self.assertEqual(report.open_risk_weight, 7)

    def test_churned_open_proposals_named(self):
        report = queue_health([
            proposal("stuck", transitions=4),
            proposal("done", status="promoted", transitions=5),
        ])
        self.assertEqual(report.churned, ("stuck",))

    def test_unknown_status_named(self):
        report = queue_health([proposal("odd", status="limbo")])
        self.assertEqual(report.unknown_status, ("odd",))
        self.assertEqual(report.open_count, 0)

    def test_description_stays_out(self):
        report = queue_health([proposal("p1")])
        self.assertNotIn("private description", str(report.to_dict()))
        self.assertNotIn("private description", report.to_markdown())

    def test_empty_queue(self):
        report = queue_health([])
        self.assertEqual(report.total, 0)
        self.assertEqual(report.triage, ())

    def test_triage_limit(self):
        report = queue_health([proposal(str(i)) for i in range(5)], triage_limit=2)
        self.assertEqual(len(report.triage), 2)
        self.assertEqual(report.open_count, 5)

    def test_bad_threshold_rejected(self):
        with self.assertRaises(ValueError):
            queue_health([], churn_threshold=-1)


if __name__ == "__main__":
    unittest.main()
