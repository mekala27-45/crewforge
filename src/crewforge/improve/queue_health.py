"""Proposal queue health over improvement loop proposals.

A promotion gate decides one proposal at a time. Nobody watches the
queue as a whole, so proposals pile up in early statuses, high risk
changes wait behind low risk ones, and a proposal that bounced through
many transitions looks the same as a fresh one. This report reads
proposal dicts from a persisted loop document and folds them into
queue health: counts by status and risk, open work weighted by risk,
churn from transition history, and the open proposals that need a
decision first.

Description text stays out of the report. Entries carry ids, status,
risk, failure counts, and transition counts, which is what a reviewer
triages on.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

OPEN_STATUSES = ("proposed", "replayed", "approved")
TERMINAL_STATUSES = ("promoted", "rejected", "rolled_back")
RISK_WEIGHTS = {"low": 1, "medium": 2, "high": 4}


@dataclass(frozen=True)
class QueueEntry:
    """One open proposal named for triage, without its description."""

    proposal_id: str
    status: str
    risk: str
    failure_count: int
    transitions: int

    @property
    def priority(self) -> int:
        return RISK_WEIGHTS.get(self.risk, 1) * (1 + self.failure_count) + self.transitions

    def to_dict(self) -> dict:
        return {
            "proposal_id": self.proposal_id,
            "status": self.status,
            "risk": self.risk,
            "failure_count": self.failure_count,
            "transitions": self.transitions,
            "priority": self.priority,
        }


@dataclass(frozen=True)
class QueueHealthReport:
    """Open queue shape, churn, and triage order for one loop."""

    total: int
    by_status: dict[str, int] = field(default_factory=dict)
    by_risk: dict[str, int] = field(default_factory=dict)
    open_count: int = 0
    terminal_count: int = 0
    unknown_status: tuple[str, ...] = ()
    churned: tuple[str, ...] = ()
    triage: tuple[QueueEntry, ...] = ()

    @property
    def open_risk_weight(self) -> int:
        return sum(RISK_WEIGHTS.get(entry.risk, 1) for entry in self.triage)

    def to_dict(self) -> dict:
        return {
            "total": self.total,
            "by_status": self.by_status,
            "by_risk": self.by_risk,
            "open_count": self.open_count,
            "terminal_count": self.terminal_count,
            "open_risk_weight": self.open_risk_weight,
            "unknown_status": list(self.unknown_status),
            "churned": list(self.churned),
            "triage": [entry.to_dict() for entry in self.triage],
        }

    def to_markdown(self) -> str:
        lines = [
            "## Proposal queue health",
            "",
            f"Proposals: {self.total}. Open: {self.open_count}. "
            f"Terminal: {self.terminal_count}. "
            f"Open risk weight: {self.open_risk_weight}.",
            "",
        ]
        for entry in self.triage:
            lines.append(
                f"- {entry.proposal_id} ({entry.status}, {entry.risk} risk, "
                f"{entry.failure_count} failures, priority {entry.priority})"
            )
        return "\n".join(lines) + "\n"


def queue_health(
    proposals: Iterable[Mapping[str, Any]],
    *,
    churn_threshold: int = 3,
    triage_limit: int = 10,
) -> QueueHealthReport:
    """Fold proposal dicts into queue counts and a triage order."""
    if churn_threshold < 0 or triage_limit < 0:
        raise ValueError("thresholds must not be negative")
    by_status: dict[str, int] = {}
    by_risk: dict[str, int] = {}
    unknown: list[str] = []
    churned: list[str] = []
    entries: list[QueueEntry] = []
    total = 0
    for row in proposals:
        if not isinstance(row, Mapping):
            raise ValueError("proposal rows must be mappings")
        total += 1
        proposal_id = str(row.get("proposal_id", "unknown"))
        status = str(row.get("status", "unknown"))
        risk = str(row.get("risk", "low"))
        by_status[status] = by_status.get(status, 0) + 1
        by_risk[risk] = by_risk.get(risk, 0) + 1
        history = row.get("history")
        transitions = len(history) if isinstance(history, list) else 0
        if transitions >= churn_threshold and status in OPEN_STATUSES:
            churned.append(proposal_id)
        if status not in OPEN_STATUSES and status not in TERMINAL_STATUSES:
            unknown.append(proposal_id)
        if status in OPEN_STATUSES:
            failures = row.get("failure_ids")
            entries.append(QueueEntry(
                proposal_id=proposal_id,
                status=status,
                risk=risk,
                failure_count=len(failures) if isinstance(failures, list) else 0,
                transitions=transitions,
            ))
    entries.sort(key=lambda entry: (-entry.priority, entry.proposal_id))
    return QueueHealthReport(
        total=total,
        by_status=dict(sorted(by_status.items())),
        by_risk=dict(sorted(by_risk.items())),
        open_count=len(entries),
        terminal_count=sum(by_status.get(s, 0) for s in TERMINAL_STATUSES),
        unknown_status=tuple(sorted(unknown)),
        churned=tuple(sorted(churned)),
        triage=tuple(entries[:triage_limit]),
    )
