import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from crewforge.improve.audit import export_loop_audit, verify_loop_audit  # noqa: E402


def document():
    return {
        "schema_version": 1,
        "current_version": "v2",
        "failures": [{"failure_id": "f1", "detail": "private failure text"}],
        "proposals": [{
            "proposal_id": "p1", "change_type": "prompt", "risk": "low",
            "status": "promoted", "failure_ids": ["f1"],
        }],
        "replay_reports": {"p1": {
            "cases": 10, "mean_baseline": 0.6, "mean_candidate": 0.8,
            "eligible": True,
        }},
        "promotions": [{
            "proposal_id": "p1", "approver": "ajay",
            "previous_version": "v1", "new_version": "v2",
        }],
        "rollbacks": [],
    }


class LoopAuditTests(unittest.TestCase):
    def test_export_orders_decisions_and_seals_chain(self):
        export = export_loop_audit(document())
        self.assertEqual([e.kind for e in export.entries],
                         ["proposal", "replay", "promotion"])
        self.assertIsNone(verify_loop_audit(export.to_dict()))
        self.assertEqual(export.counts_by_kind()["promotion"], 1)
        self.assertEqual(export.head_hash, export.entries[-1].entry_hash)

    def test_failure_detail_stays_out(self):
        export = export_loop_audit(document())
        self.assertNotIn("private failure text", str(export.to_dict()))

    def test_edited_entry_breaks_verification_at_index(self):
        payload = export_loop_audit(document()).to_dict()
        payload["entries"][1]["summary"]["mean_candidate"] = 0.99
        self.assertEqual(verify_loop_audit(payload), 1)

    def test_dropped_entry_breaks_verification(self):
        payload = export_loop_audit(document()).to_dict()
        del payload["entries"][0]
        self.assertEqual(verify_loop_audit(payload), 0)

    def test_reordered_entries_break_verification(self):
        payload = export_loop_audit(document()).to_dict()
        payload["entries"][0], payload["entries"][1] = (
            payload["entries"][1], payload["entries"][0])
        self.assertEqual(verify_loop_audit(payload), 0)

    def test_head_hash_tamper_detected(self):
        payload = export_loop_audit(document()).to_dict()
        payload["head_hash"] = "f" * 64
        self.assertEqual(verify_loop_audit(payload), 3)

    def test_rollback_entries_included(self):
        doc = document()
        doc["rollbacks"] = [{
            "proposal_id": "p1", "actor": "ajay", "reason": "live regression",
            "restored_version": "v1",
        }]
        export = export_loop_audit(doc)
        self.assertEqual(export.entries[-1].kind, "rollback")
        self.assertIsNone(verify_loop_audit(export.to_dict()))

    def test_empty_document_has_genesis_head(self):
        export = export_loop_audit({"current_version": "v1"})
        self.assertEqual(export.entries, ())
        self.assertEqual(len(export.head_hash), 64)
        self.assertIsNone(verify_loop_audit(export.to_dict()))

    def test_missing_current_version_rejected(self):
        with self.assertRaises(ValueError):
            export_loop_audit({"proposals": []})

    def test_markdown_names_version_and_entries(self):
        text = export_loop_audit(document()).to_markdown()
        self.assertIn("v2", text)
        self.assertIn("promotion p1", text)

    def test_export_is_deterministic(self):
        first = export_loop_audit(copy.deepcopy(document()))
        second = export_loop_audit(copy.deepcopy(document()))
        self.assertEqual(first.to_dict(), second.to_dict())


if __name__ == "__main__":
    unittest.main()
