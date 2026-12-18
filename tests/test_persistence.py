import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from crewforge.improve import (
    ImprovementLoop,
    ReplayCase,
    load_loop,
    loop_from_dict,
    loop_to_dict,
    save_loop,
)


def built_loop():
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
    loop.replay(
        "p1",
        [ReplayCase(f"c{i}", 0.70, 0.79, baseline_tokens=1000, candidate_tokens=1050)
         for i in range(6)],
    )
    loop.decide("p1", approver="lead", new_version="workflow-v2")
    return loop


class PersistenceTests(unittest.TestCase):
    def test_round_trip_preserves_state(self):
        loop = built_loop()
        restored = loop_from_dict(loop_to_dict(loop))
        self.assertEqual(restored.gate.current_version, "workflow-v2")
        self.assertEqual(len(restored.failures), 2)
        self.assertEqual(restored.proposals.get("p1").status, "promoted")
        self.assertTrue(restored.reports["p1"].eligible)
        self.assertEqual(len(restored.gate.promotions), 1)

    def test_save_and_load_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = save_loop(built_loop(), Path(tmp) / "state" / "loop.json")
            restored = load_loop(path)
            self.assertEqual(restored.gate.current_version, "workflow-v2")

    def test_rollback_works_after_restore(self):
        restored = loop_from_dict(loop_to_dict(built_loop()))
        outcome = restored.rollback("p1", actor="lead", reason="live regression")
        self.assertEqual(outcome["current_version"], "workflow-v1")

    def test_wrong_schema_version_rejected(self):
        payload = loop_to_dict(built_loop())
        payload["schema_version"] = 99
        with self.assertRaises(ValueError):
            loop_from_dict(payload)

    def test_duplicate_failure_rejected_on_load(self):
        payload = loop_to_dict(built_loop())
        payload["failures"].append(dict(payload["failures"][0]))
        with self.assertRaises(ValueError):
            loop_from_dict(payload)

    def test_report_for_unknown_proposal_rejected(self):
        payload = loop_to_dict(built_loop())
        payload["replay_reports"]["ghost"] = payload["replay_reports"]["p1"]
        with self.assertRaises(ValueError):
            loop_from_dict(payload)

    def test_invalid_json_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "loop.json"
            path.write_text("{not json")
            with self.assertRaises(ValueError):
                load_loop(path)

    def test_saved_file_is_sorted_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = save_loop(built_loop(), Path(tmp) / "loop.json")
            payload = json.loads(path.read_text())
            self.assertEqual(payload["schema_version"], 1)
            self.assertEqual(list(payload.keys()), sorted(payload.keys()))


if __name__ == "__main__":
    unittest.main()
