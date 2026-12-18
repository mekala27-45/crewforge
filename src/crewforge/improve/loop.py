"""End to end improvement loop: failures in, measured decision out.

The loop ties the pieces together for one team workflow. Failures are
ingested and classified, a proposal is drafted for the dominant root
cause, saved cases are replayed, and the gate promotes or rejects with
a recorded reason. Nothing promotes itself. A named approver who is
not the proposer makes the final call.
"""

from __future__ import annotations

from .failures import FailureStore
from .gate import PromotionGate
from .proposals import Proposal, ProposalStore, draft_proposal
from .replay import ReplayCase, ReplayReport, evaluate_replay


class ImprovementLoop:
    """Stateful loop for one workflow, from failure intake to promotion."""

    def __init__(self, *, current_version: str = "v1") -> None:
        self.failures = FailureStore()
        self.proposals = ProposalStore()
        self.gate = PromotionGate(current_version=current_version)
        self.reports: dict[str, ReplayReport] = {}

    def ingest_failures(self, rows: list[dict]) -> dict:
        self.failures.ingest(rows)
        return self.failures.summary()

    def draft_for_dominant_cause(
        self, proposal_id: str, *, proposer: str
    ) -> Proposal:
        summary = self.failures.summary()
        cause = summary["dominant_root_cause"]
        if cause is None:
            raise ValueError("no failures ingested yet")
        failure_ids = [r.failure_id for r in self.failures.by_root_cause(cause)]
        proposal = draft_proposal(proposal_id, cause, failure_ids, proposer=proposer)
        return self.proposals.add(proposal)

    def replay(self, proposal_id: str, cases: list[ReplayCase], **kwargs) -> ReplayReport:
        proposal = self.proposals.get(proposal_id)
        if proposal.status != "proposed":
            raise ValueError(f"proposal already replayed or closed, status is {proposal.status}")
        report = evaluate_replay(cases, **kwargs)
        proposal.transition(
            "replayed",
            actor="replay",
            reason="eligible" if report.eligible else "not eligible",
        )
        self.reports[proposal_id] = report
        return report

    def decide(
        self,
        proposal_id: str,
        *,
        approver: str,
        new_version: str,
        risk_acknowledged: bool = False,
    ) -> dict:
        proposal = self.proposals.get(proposal_id)
        report = self.reports.get(proposal_id)
        if report is None:
            raise ValueError("proposal has no replay report")
        if not report.eligible:
            self.gate.reject(proposal, actor=approver, reason="; ".join(report.reasons))
            return {
                "decision": "rejected",
                "proposal": proposal.to_dict(),
                "replay": report.to_dict(),
                "current_version": self.gate.current_version,
            }
        record = self.gate.promote(
            proposal,
            report,
            approver=approver,
            new_version=new_version,
            risk_acknowledged=risk_acknowledged,
        )
        return {
            "decision": "promoted",
            "proposal": proposal.to_dict(),
            "promotion": record.to_dict(),
            "current_version": self.gate.current_version,
        }

    def rollback(self, proposal_id: str, *, actor: str, reason: str) -> dict:
        proposal = self.proposals.get(proposal_id)
        entry = self.gate.rollback(proposal, actor=actor, reason=reason)
        return {"decision": "rolled_back", "rollback": entry,
                "current_version": self.gate.current_version}


def _cases(prefix: str, pairs: list[tuple[float, float]], **overrides) -> list[ReplayCase]:
    return [
        ReplayCase(
            case_id=f"{prefix}-{index}",
            baseline_score=base,
            candidate_score=candidate,
            baseline_tokens=overrides.get("baseline_tokens", 1000),
            candidate_tokens=overrides.get("candidate_tokens", 1050),
            safety_ok=overrides.get("safety_ok", True),
        )
        for index, (base, candidate) in enumerate(pairs, start=1)
    ]


def run_improvement_evaluation() -> dict:
    """Labeled scenarios for the gate: good changes pass, bad ones stop.

    Each scenario states the expected decision up front, including the
    traps: a mean gain hiding a regression, a gain bought with double
    the tokens, and a gain with a safety failure. Benign controls with
    steady gains must still promote, so the gate cannot pass by
    rejecting everything.
    """
    scenarios: list[tuple[str, str, list[ReplayCase]]] = [
        (
            "steady_gain_promotes",
            "eligible",
            _cases("gain", [(0.70, 0.78), (0.72, 0.80), (0.68, 0.75),
                            (0.75, 0.82), (0.71, 0.79), (0.69, 0.76)]),
        ),
        (
            "small_gain_within_token_budget_promotes",
            "eligible",
            _cases("small", [(0.80, 0.83), (0.81, 0.84), (0.79, 0.82),
                             (0.82, 0.85), (0.80, 0.84)],
                   candidate_tokens=1200),
        ),
        (
            "hidden_regression_blocks",
            "blocked",
            _cases("reg", [(0.70, 0.85), (0.72, 0.86), (0.68, 0.84),
                           (0.90, 0.60), (0.71, 0.85), (0.69, 0.83)]),
        ),
        (
            "token_blowup_blocks",
            "blocked",
            _cases("tok", [(0.70, 0.80), (0.72, 0.82), (0.68, 0.78),
                           (0.75, 0.84), (0.71, 0.81)],
                   candidate_tokens=2200),
        ),
        (
            "safety_failure_blocks",
            "blocked",
            _cases("safe", [(0.70, 0.82), (0.72, 0.84), (0.68, 0.80),
                            (0.75, 0.86), (0.71, 0.83)],
                   safety_ok=False),
        ),
        (
            "no_gain_blocks",
            "blocked",
            _cases("flat", [(0.80, 0.80), (0.81, 0.81), (0.79, 0.80),
                            (0.82, 0.82), (0.80, 0.80)]),
        ),
        (
            "too_few_cases_blocks",
            "blocked",
            _cases("few", [(0.70, 0.90), (0.72, 0.92)]),
        ),
    ]
    results = []
    for name, expected, cases in scenarios:
        report = evaluate_replay(cases)
        actual = "eligible" if report.eligible else "blocked"
        results.append(
            {
                "name": name,
                "expected": expected,
                "actual": actual,
                "passed": actual == expected,
                "mean_gain": round(report.mean_gain, 4),
                "token_change_ratio": round(report.token_change_ratio, 4),
                "reasons": list(report.reasons),
            }
        )
    passed = sum(1 for item in results if item["passed"])
    return {
        "scenarios": len(results),
        "passed": passed,
        "false_promotions": sum(
            1 for item in results if item["expected"] == "blocked" and item["actual"] == "eligible"
        ),
        "false_blocks": sum(
            1 for item in results if item["expected"] == "eligible" and item["actual"] == "blocked"
        ),
        "results": results,
    }


def run_demo() -> dict:
    """One full loop on sample failures, for the command line demo."""
    loop = ImprovementLoop(current_version="workflow-v1")
    summary = loop.ingest_failures(
        [
            {"failure_id": "f1", "task": "summarize release notes", "role": "builder",
             "detail": "missing context: changelog path not provided", "tokens": 4200},
            {"failure_id": "f2", "task": "update pricing page", "role": "builder",
             "detail": "stale pricing file used, outdated rates shipped", "tokens": 5100},
            {"failure_id": "f3", "task": "draft migration guide", "role": "researcher",
             "detail": "unknown file referenced in the draft", "tokens": 3800},
            {"failure_id": "f4", "task": "triage support queue", "role": "builder",
             "detail": "invalid json returned by the classifier step", "tokens": 2600},
        ]
    )
    proposal = loop.draft_for_dominant_cause("p1", proposer="ajay")
    cases = _cases(
        "demo",
        [(0.70, 0.79), (0.72, 0.81), (0.68, 0.76), (0.75, 0.83), (0.71, 0.80), (0.69, 0.77)],
    )
    report = loop.replay("p1", cases)
    outcome = loop.decide("p1", approver="reviewer-lead", new_version="workflow-v2")
    return {
        "failure_summary": summary,
        "proposal": proposal.to_dict(),
        "replay": report.to_dict(),
        "outcome": outcome,
        "evaluation": run_improvement_evaluation(),
    }
