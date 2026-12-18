"""Hash chained audit export for improvement loop decisions.

The loop record explains why a workflow changed. When that record is
shared for review, a reader needs to know it was not edited after the
fact. This export folds the persisted loop document into an ordered
decision log: proposals, replay verdicts, promotions, and rollbacks,
each entry sealed with a hash over its canonical form plus the
previous entry hash. Editing, dropping, or reordering an entry breaks
verification at that index, and the head hash is the value to anchor
in append only storage.

The export reads the same versioned JSON document persistence writes,
so it works on a saved loop without loading live stores. Failure
detail text stays out of the export. Entries carry ids, versions,
scores, and reasons, which is what a reviewer needs and nothing a
failure log happened to contain.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

GENESIS_HASH = "0" * 64
AUDIT_KIND = "crewforge-loop-audit"


def _canonical(payload: Mapping[str, Any]) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)


def _seal(previous_hash: str, payload: Mapping[str, Any]) -> str:
    material = previous_hash + _canonical(payload)
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class AuditEntry:
    """One sealed decision in the exported log."""

    index: int
    kind: str
    subject_id: str
    summary: dict
    previous_hash: str
    entry_hash: str

    def payload(self) -> dict:
        return {
            "index": self.index,
            "kind": self.kind,
            "subject_id": self.subject_id,
            "summary": self.summary,
        }

    def to_dict(self) -> dict:
        return {
            **self.payload(),
            "previous_hash": self.previous_hash,
            "entry_hash": self.entry_hash,
        }


@dataclass(frozen=True)
class AuditExport:
    """The sealed decision log for one loop document."""

    current_version: str
    entries: tuple[AuditEntry, ...]

    @property
    def head_hash(self) -> str:
        return self.entries[-1].entry_hash if self.entries else GENESIS_HASH

    def counts_by_kind(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for entry in self.entries:
            counts[entry.kind] = counts.get(entry.kind, 0) + 1
        return counts

    def to_dict(self) -> dict:
        return {
            "kind": AUDIT_KIND,
            "current_version": self.current_version,
            "entry_count": len(self.entries),
            "counts_by_kind": self.counts_by_kind(),
            "head_hash": self.head_hash,
            "entries": [entry.to_dict() for entry in self.entries],
        }

    def to_markdown(self) -> str:
        lines = [
            "## Improvement loop audit",
            "",
            f"Current version: {self.current_version}. "
            f"Entries: {len(self.entries)}. Head hash: {self.head_hash[:12]}.",
            "",
        ]
        for entry in self.entries:
            lines.append(f"- {entry.index}. {entry.kind} {entry.subject_id}")
        return "\n".join(lines) + "\n"


def _rows(document: Mapping[str, Any], key: str) -> list:
    rows = document.get(key, [])
    if not isinstance(rows, list):
        raise ValueError(f"loop document {key} must be a list")
    return rows


def export_loop_audit(document: Mapping[str, Any]) -> AuditExport:
    """Seal proposals, replay verdicts, promotions, and rollbacks."""
    if not isinstance(document, Mapping):
        raise ValueError("loop document must be a mapping")
    current_version = document.get("current_version")
    if not isinstance(current_version, str) or not current_version.strip():
        raise ValueError("loop document needs a current_version")

    planned: list[tuple[str, str, dict]] = []
    for row in _rows(document, "proposals"):
        if not isinstance(row, Mapping):
            raise ValueError("proposal rows must be mappings")
        planned.append((
            "proposal",
            str(row.get("proposal_id", "unknown")),
            {
                "change_type": row.get("change_type"),
                "risk": row.get("risk"),
                "status": row.get("status"),
                "failure_count": len(row.get("failure_ids", []))
                if isinstance(row.get("failure_ids"), list) else None,
            },
        ))
    reports = document.get("replay_reports", {})
    if not isinstance(reports, Mapping):
        raise ValueError("loop document replay_reports must be a mapping")
    for proposal_id in sorted(reports):
        report = reports[proposal_id]
        if not isinstance(report, Mapping):
            raise ValueError("replay report rows must be mappings")
        planned.append((
            "replay",
            str(proposal_id),
            {
                "cases": report.get("cases"),
                "mean_baseline": report.get("mean_baseline"),
                "mean_candidate": report.get("mean_candidate"),
                "eligible": report.get("eligible"),
            },
        ))
    for row in _rows(document, "promotions"):
        if not isinstance(row, Mapping):
            raise ValueError("promotion rows must be mappings")
        planned.append((
            "promotion",
            str(row.get("proposal_id", "unknown")),
            {
                "previous_version": row.get("previous_version"),
                "new_version": row.get("new_version"),
                "approver": row.get("approver"),
            },
        ))
    for row in _rows(document, "rollbacks"):
        if isinstance(row, Mapping):
            planned.append((
                "rollback",
                str(row.get("proposal_id", "unknown")),
                {
                    "restored_version": row.get("restored_version"),
                    "actor": row.get("actor"),
                    "reason": row.get("reason"),
                },
            ))
        else:
            planned.append(("rollback", "unknown", {"reason": str(row)}))

    entries: list[AuditEntry] = []
    previous = GENESIS_HASH
    for index, (kind, subject_id, summary) in enumerate(planned):
        payload = {"index": index, "kind": kind, "subject_id": subject_id, "summary": summary}
        entry_hash = _seal(previous, payload)
        entries.append(AuditEntry(index, kind, subject_id, summary, previous, entry_hash))
        previous = entry_hash
    return AuditExport(current_version.strip(), tuple(entries))


def verify_loop_audit(export: Mapping[str, Any]) -> int | None:
    """Return the first broken entry index, or None when the chain holds."""
    if not isinstance(export, Mapping) or export.get("kind") != AUDIT_KIND:
        raise ValueError("audit export kind does not match")
    rows = export.get("entries")
    if not isinstance(rows, list):
        raise ValueError("audit entries must be a list")
    previous = GENESIS_HASH
    for index, row in enumerate(rows):
        if not isinstance(row, Mapping):
            return index
        payload = {
            "index": row.get("index"),
            "kind": row.get("kind"),
            "subject_id": row.get("subject_id"),
            "summary": row.get("summary"),
        }
        if row.get("index") != index or row.get("previous_hash") != previous:
            return index
        if row.get("entry_hash") != _seal(previous, payload):
            return index
        previous = str(row["entry_hash"])
    if export.get("head_hash") not in (None, previous):
        return len(rows)
    return None
