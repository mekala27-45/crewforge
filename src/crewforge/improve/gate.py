"""Promotion gate and rollback record.

Promotion is where an improvement loop can do real damage, so the gate
is strict by design. The approver must be a different person from the
proposer, replay must be eligible, and high risk changes need an
explicit risk acknowledgement. Every promotion records the version it
replaced, so rollback is a recorded decision instead of archaeology.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .proposals import Proposal
from .replay import ReplayReport


@dataclass(frozen=True)
class PromotionRecord:
    """What was promoted, by whom, and what rollback restores."""

    proposal_id: str
    approver: str
    previous_version: str
    new_version: str
    replay: dict

    def to_dict(self) -> dict:
        return {
            "proposal_id": self.proposal_id,
            "approver": self.approver,
            "previous_version": self.previous_version,
            "new_version": self.new_version,
            "replay": self.replay,
        }


@dataclass
class PromotionGate:
    """Decides promotion and rollback for replayed proposals."""

    current_version: str = "v1"
    promotions: list[PromotionRecord] = field(default_factory=list)
    rollbacks: list[dict] = field(default_factory=list)

    def promote(
        self,
        proposal: Proposal,
        report: ReplayReport,
        *,
        approver: str,
        new_version: str,
        risk_acknowledged: bool = False,
    ) -> PromotionRecord:
        if proposal.status != "replayed":
            raise ValueError(
                f"proposal must be replayed before promotion, status is {proposal.status}"
            )
        if not approver.strip():
            raise ValueError("approver is required")
        if approver.strip() == proposal.proposer.strip():
            raise ValueError("approver must differ from proposer")
        if not report.eligible:
            raise ValueError("replay is not eligible: " + "; ".join(report.reasons))
        if proposal.risk == "high" and not risk_acknowledged:
            raise ValueError("high risk proposal needs explicit risk acknowledgement")
        if not new_version.strip() or new_version.strip() == self.current_version:
            raise ValueError("new_version must differ from the current version")

        record = PromotionRecord(
            proposal_id=proposal.proposal_id,
            approver=approver.strip(),
            previous_version=self.current_version,
            new_version=new_version.strip(),
            replay=report.to_dict(),
        )
        proposal.transition("promoted", actor=approver.strip(), reason="replay eligible")
        self.current_version = record.new_version
        self.promotions.append(record)
        return record

    def reject(self, proposal: Proposal, *, actor: str, reason: str) -> None:
        if not reason.strip():
            raise ValueError("rejection reason is required")
        proposal.transition("rejected", actor=actor, reason=reason.strip())

    def rollback(self, proposal: Proposal, *, actor: str, reason: str) -> dict:
        if proposal.status != "promoted":
            raise ValueError(f"only a promoted proposal can roll back, status is {proposal.status}")
        if not reason.strip():
            raise ValueError("rollback reason is required")
        matching = [p for p in self.promotions if p.proposal_id == proposal.proposal_id]
        if not matching:
            raise ValueError("no promotion record found for this proposal")
        record = matching[-1]
        proposal.transition("rolled_back", actor=actor, reason=reason.strip())
        self.current_version = record.previous_version
        entry = {
            "proposal_id": proposal.proposal_id,
            "actor": actor,
            "reason": reason.strip(),
            "restored_version": record.previous_version,
        }
        self.rollbacks.append(entry)
        return entry
