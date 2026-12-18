"""Deterministic task routing across team roles."""

from __future__ import annotations

import re
from dataclasses import dataclass

ROLE_SIGNALS: dict[str, tuple[str, ...]] = {
    "researcher": (
        "research", "compare", "survey", "literature", "benchmark", "market",
        "investigate", "find", "explore", "papers", "trends", "evaluate options",
    ),
    "builder": (
        "build", "implement", "code", "api", "pipeline", "deploy", "fix",
        "refactor", "database", "dashboard", "model", "train", "workflow",
        "system", "integration", "service", "app",
    ),
    "reviewer": (
        "review", "test", "audit", "security", "quality", "verify",
        "validate", "risk", "compliance", "check",
    ),
}

ROLE_DUTIES = {
    "planner": "Break the task into ordered steps with owners and acceptance checks.",
    "researcher": "Gather evidence, compare options, and cite sources for each claim.",
    "builder": "Implement the smallest complete slice and run it end to end.",
    "reviewer": "Check correctness, security, and failure modes before sign off.",
    "router": "Assign each step to one role and record why.",
}


@dataclass
class Assignment:
    role: str
    score: int
    reasons: list[str]
    duty: str

    def to_dict(self) -> dict:
        return {"role": self.role, "score": self.score, "reasons": self.reasons, "duty": self.duty}


def route_task(task: str) -> list[Assignment]:
    """Assign a task to roles. Planner opens, reviewer closes, always."""
    text = task.lower()
    scored: list[Assignment] = []
    for role, signals in ROLE_SIGNALS.items():
        hits = [signal for signal in signals if re.search(r"\b" + re.escape(signal) + r"\b", text)]
        if hits:
            scored.append(
                Assignment(
                    role=role,
                    score=len(hits),
                    reasons=[f"matched signal: {hit}" for hit in hits],
                    duty=ROLE_DUTIES[role],
                )
            )
    if not scored:
        scored.append(
            Assignment(
                role="builder",
                score=0,
                reasons=["no specialist signal matched, default owner"],
                duty=ROLE_DUTIES["builder"],
            )
        )
    # Stable order: researcher before builder before reviewer, regardless
    # of score, so evidence lands before implementation.
    order = {"researcher": 0, "builder": 1, "reviewer": 2}
    scored.sort(key=lambda item: order[item.role])
    assignments = [
        Assignment("planner", 0, ["every task starts with a plan"], ROLE_DUTIES["planner"]),
        *scored,
    ]
    if all(item.role != "reviewer" for item in assignments):
        assignments.append(
            Assignment("reviewer", 0, ["every task ends with a review"], ROLE_DUTIES["reviewer"])
        )
    return assignments
