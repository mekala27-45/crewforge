import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from crewforge.improve.role_load import role_load_report  # noqa: E402

FAILURES = [{"role": "planner"}, {"role": "planner"}, {"role": "coder"}]
PROPOSALS = [{"role": "coder"}]


class RoleLoadTests(unittest.TestCase):
    def test_load_and_uncovered(self):
        report = role_load_report(FAILURES, PROPOSALS)
        self.assertEqual(report.failures, 3)
        self.assertEqual(report.busiest_role, "planner")
        self.assertEqual(report.uncovered_roles, ("planner",))

    def test_role_rows(self):
        report = role_load_report(FAILURES, PROPOSALS)
        rows = {role.role: role for role in report.roles}
        self.assertEqual(rows["coder"].proposals, 1)
        self.assertEqual(rows["planner"].failures, 2)

    def test_unknown_role_bucket(self):
        report = role_load_report([{}], [])
        self.assertEqual(report.roles[0].role, "unknown")

    def test_empty_loop(self):
        report = role_load_report([], [])
        self.assertEqual(report.failures, 0)
        self.assertIsNone(report.busiest_role)

    def test_markdown_counts(self):
        self.assertIn("Uncovered roles: 1",
                      role_load_report(FAILURES, PROPOSALS).to_markdown())


if __name__ == "__main__":
    unittest.main()
