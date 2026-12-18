import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from crewforge.cli import main
from crewforge.improve import (
    FailureRecord,
    FailureStore,
    ImprovementLoop,
    Proposal,
    ProposalStore,
    ReplayCase,
    classify_failure,
    evaluate_replay,
    redact,
    run_demo,
    run_improvement_evaluation,
)


def good_cases():
    return [
        ReplayCase(f"c{i}", 0.70, 0.79, baseline_tokens=1000, candidate_tokens=1050)
        for i in range(6)
    ]


class FailureTests(unittest.TestCase):
    def test_classification_buckets(self):
        self.assertEqual(classify_failure("request timed out after 30s"), "timeout")
        self.assertEqual(classify_failure("write_file denied, not allowlisted"), "tool_policy")
        self.assertEqual(classify_failure("stale pricing file used"), "missing_context")
        self.assertEqual(classify_failure("invalid json from classifier"), "format")
        self.assertEqual(classify_failure("something odd happened"), "unknown")

    def test_secret_redaction(self):
        cleaned = redact("key sk-abcdefgh12345678 and api_key=supersecretvalue")
        self.assertNotIn("sk-abcdefgh", cleaned)
        self.assertNotIn("supersecretvalue", cleaned)
        self.assertIn("[redacted]", cleaned)

    def test_store_summary_and_duplicates(self):
        store = FailureStore()
        store.add(FailureRecord.create("f1", "task", "builder", "stale file", tokens=100))
        store.add(FailureRecord.create("f2", "task", "builder", "unknown file", tokens=50))
        store.add(FailureRecord.create("f3", "task", "builder", "timed out", tokens=10))
        summary = store.summary()
        self.assertEqual(summary["dominant_root_cause"], "missing_context")
        self.assertEqual(summary["tokens_by_root_cause"]["missing_context"], 150)
        with self.assertRaises(ValueError):
            store.add(FailureRecord.create("f1", "task", "builder", "stale file"))


class ProposalTests(unittest.TestCase):
    def test_duplicate_content_rejected(self):
        store = ProposalStore()
        store.add(Proposal("p1", "checklist", "Check sources first.", proposer="ajay"))
        with self.assertRaises(ValueError):
            store.add(Proposal("p2", "checklist", "check  sources first.", proposer="ajay"))

    def test_invalid_transition_rejected(self):
        proposal = Proposal("p1", "checklist", "Check sources first.", proposer="ajay")
        with self.assertRaises(ValueError):
            proposal.transition("promoted", actor="lead")

    def test_invalid_change_type_rejected(self):
        with self.assertRaises(ValueError):
            Proposal("p1", "rewrite_everything", "Do it.", proposer="ajay")


class ReplayTests(unittest.TestCase):
    def test_steady_gain_eligible(self):
        report = evaluate_replay(good_cases())
        self.assertTrue(report.eligible)
        self.assertAlmostEqual(report.mean_gain, 0.09, places=4)

    def test_hidden_regression_blocks(self):
        cases = good_cases()
        cases[0] = ReplayCase("c0", 0.95, 0.60, baseline_tokens=1000, candidate_tokens=1000)
        report = evaluate_replay(cases)
        self.assertFalse(report.eligible)
        self.assertIn("c0", report.regressions)

    def test_token_blowup_blocks(self):
        cases = [
            ReplayCase(f"c{i}", 0.70, 0.85, baseline_tokens=1000, candidate_tokens=3000)
            for i in range(6)
        ]
        self.assertFalse(evaluate_replay(cases).eligible)

    def test_safety_failure_blocks(self):
        cases = good_cases()
        cases[1] = ReplayCase("c1", 0.70, 0.90, safety_ok=False)
        report = evaluate_replay(cases)
        self.assertFalse(report.eligible)
        self.assertEqual(report.safety_failures, ("c1",))

    def test_too_few_cases_blocks(self):
        self.assertFalse(evaluate_replay(good_cases()[:2]).eligible)

    def test_invalid_score_rejected(self):
        with self.assertRaises(ValueError):
            ReplayCase("c1", 1.5, 0.5)


class LoopTests(unittest.TestCase):
    def make_loop(self):
        loop = ImprovementLoop(current_version="workflow-v1")
        loop.ingest_failures(
            [
                {"failure_id": "f1", "task": "a", "role": "builder",
                 "detail": "missing context: path not provided", "tokens": 100},
                {"failure_id": "f2", "task": "b", "role": "builder",
                 "detail": "stale file used", "tokens": 100},
            ]
        )
        loop.draft_for_dominant_cause("p1", proposer="ajay")
        return loop

    def test_full_loop_promotes_with_separate_approver(self):
        loop = self.make_loop()
        report = loop.replay("p1", good_cases())
        self.assertTrue(report.eligible)
        outcome = loop.decide("p1", approver="lead", new_version="workflow-v2")
        self.assertEqual(outcome["decision"], "promoted")
        self.assertEqual(loop.gate.current_version, "workflow-v2")

    def test_self_approval_rejected(self):
        loop = self.make_loop()
        loop.replay("p1", good_cases())
        with self.assertRaises(ValueError):
            loop.decide("p1", approver="ajay", new_version="workflow-v2")

    def test_ineligible_replay_rejects_with_reasons(self):
        loop = self.make_loop()
        loop.replay("p1", good_cases()[:2])
        outcome = loop.decide("p1", approver="lead", new_version="workflow-v2")
        self.assertEqual(outcome["decision"], "rejected")
        self.assertEqual(loop.gate.current_version, "workflow-v1")

    def test_rollback_restores_previous_version(self):
        loop = self.make_loop()
        loop.replay("p1", good_cases())
        loop.decide("p1", approver="lead", new_version="workflow-v2")
        outcome = loop.rollback("p1", actor="lead", reason="regression in production")
        self.assertEqual(outcome["current_version"], "workflow-v1")

    def test_evaluation_scenarios_all_pass(self):
        result = run_improvement_evaluation()
        self.assertEqual(result["passed"], result["scenarios"])
        self.assertEqual(result["false_promotions"], 0)
        self.assertEqual(result["false_blocks"], 0)

    def test_demo_and_cli(self):
        demo = run_demo()
        self.assertEqual(demo["outcome"]["decision"], "promoted")
        self.assertEqual(main(["improve", "--json"]), 0)


if __name__ == "__main__":
    unittest.main()
