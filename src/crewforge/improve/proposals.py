"""Change proposals with a guarded lifecycle.

A proposal is a small, reviewable change to how the team works: a prompt
rule, a routing rule, a policy rule, or a checklist step. Proposals move
through a fixed lifecycle and cannot skip replay or promotion review.
The store rejects duplicate proposals so the same fix is not reviewed
twice under two names.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field

CHANGE_TYPES = ("prompt_rule", "routing_rule", "policy_rule", "checklist")
RISKS = ("low", "medium", "high")

# Status transitions. Promotion and rollback are handled by the gate,
# which records who approved and what to restore.
_TRANSITIONS: dict[str, tuple[str, ...]] = {
    "proposed": ("replayed", "rejected"),
    "replayed": ("promoted", "rejected"),
    "promoted": ("rolled_back",),
    "rejected": (),
    "rolled_back": (),
}

# Deterministic first draft per root cause. A person edits the wording
# before replay. The point is a concrete starting change tied to the
# dominant failure bucket, not free form advice.
_TEMPLATES: dict[str, tuple[str, str, str]] = {
    "missing_context": (
        "checklist",
        "Require the planner to attach source file paths and freshness dates before the builder starts.",
        "medium",
    ),
    "tool_policy": (
        "policy_rule",
        "Add a preflight policy check step so denied calls are caught before the run starts.",
        "medium",
    ),
    "wrong_tool": (
        "routing_rule",
        "Route tasks that name a data source to the researcher before any write tool is used.",
        "low",
    ),
    "format": (
        "prompt_rule",
        "Require structured output validation with one repair retry before a step is accepted.",
        "low",
    ),
    "timeout": (
        "checklist",
        "Split long steps at a token budget checkpoint and resume from the last verified output.",
        "medium",
    ),
    "quality": (
        "checklist",
        "Require the reviewer to check every claim against a cited source before approval.",
        "low",
    ),
    "unknown": (
        "checklist",
        "Require a failure note with task, role, and expected output before the next run.",
        "low",
    ),
}


def _fingerprint(change_type: str, description: str) -> str:
    normalized = re.sub(r"\s+", " ", description.strip().lower())
    return hashlib.sha256(f"{change_type}:{normalized}".encode()).hexdigest()[:16]


@dataclass
class Proposal:
    """One proposed change and where it sits in the lifecycle."""

    proposal_id: str
    change_type: str
    description: str
    proposer: str
    failure_ids: tuple[str, ...] = ()
    risk: str = "low"
    status: str = "proposed"
    history: list[dict] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.change_type not in CHANGE_TYPES:
            raise ValueError(f"unknown change_type: {self.change_type}")
        if self.risk not in RISKS:
            raise ValueError(f"unknown risk: {self.risk}")
        if not self.description.strip():
            raise ValueError("description is required")
        if not self.proposer.strip():
            raise ValueError("proposer is required")

    @property
    def fingerprint(self) -> str:
        return _fingerprint(self.change_type, self.description)

    def transition(self, next_status: str, *, actor: str, reason: str = "") -> None:
        allowed = _TRANSITIONS.get(self.status, ())
        if next_status not in allowed:
            raise ValueError(f"cannot move proposal from {self.status} to {next_status}")
        self.history.append(
            {"from": self.status, "to": next_status, "actor": actor, "reason": reason}
        )
        self.status = next_status

    def to_dict(self) -> dict:
        return {
            "proposal_id": self.proposal_id,
            "change_type": self.change_type,
            "description": self.description,
            "proposer": self.proposer,
            "failure_ids": list(self.failure_ids),
            "risk": self.risk,
            "status": self.status,
            "fingerprint": self.fingerprint,
            "history": list(self.history),
        }


class ProposalStore:
    """Proposal registry with duplicate and identity checks."""

    def __init__(self) -> None:
        self._proposals: dict[str, Proposal] = {}
        self._fingerprints: dict[str, str] = {}

    def add(self, proposal: Proposal) -> Proposal:
        if proposal.proposal_id in self._proposals:
            raise ValueError(f"duplicate proposal_id: {proposal.proposal_id}")
        existing = self._fingerprints.get(proposal.fingerprint)
        if existing is not None:
            raise ValueError(f"duplicate proposal content, already stored as {existing}")
        self._proposals[proposal.proposal_id] = proposal
        self._fingerprints[proposal.fingerprint] = proposal.proposal_id
        return proposal

    def get(self, proposal_id: str) -> Proposal:
        try:
            return self._proposals[proposal_id]
        except KeyError:
            raise KeyError(f"unknown proposal_id: {proposal_id}") from None

    def __len__(self) -> int:
        return len(self._proposals)


def draft_proposal(
    proposal_id: str,
    root_cause: str,
    failure_ids: list[str],
    *,
    proposer: str,
) -> Proposal:
    """Draft a concrete proposal for a dominant root cause bucket."""
    change_type, description, risk = _TEMPLATES.get(root_cause, _TEMPLATES["unknown"])
    return Proposal(
        proposal_id=proposal_id,
        change_type=change_type,
        description=description,
        proposer=proposer,
        failure_ids=tuple(failure_ids),
        risk=risk,
    )
