"""Role load report over loop failure and proposal records.

Failures concentrate by root cause. They also concentrate by role,
and a role carrying most failures while receiving few proposals is
where the loop is not looking. This report folds failure and
proposal counts by role into load share and the roles with failures
but no proposals.

Roles are read as recorded. A renamed role splits its load across
two names until the records catch up.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class RoleLoad:
    """Failure and proposal counts for one role."""

    role: str
    failures: int
    proposals: int

    def to_dict(self) -> dict:
        return {
            "role": self.role,
            "failures": self.failures,
            "proposals": self.proposals,
        }


@dataclass(frozen=True)
class RoleLoadReport:
    """Role concentration shape across the loop."""

    failures: int
    proposals: int
    roles: tuple[RoleLoad, ...] = field(default_factory=tuple)

    @property
    def uncovered_roles(self) -> tuple[str, ...]:
        return tuple(
            role.role for role in self.roles
            if role.failures > 0 and role.proposals == 0
        )

    @property
    def busiest_role(self) -> str | None:
        return self.roles[0].role if self.roles else None

    def to_dict(self) -> dict:
        return {
            "failures": self.failures,
            "proposals": self.proposals,
            "busiest_role": self.busiest_role,
            "uncovered_roles": list(self.uncovered_roles),
            "roles": [role.to_dict() for role in self.roles],
        }

    def to_markdown(self) -> str:
        return (
            "## Role load\n\n"
            f"Failures: {self.failures}. Proposals: {self.proposals}. "
            f"Busiest role: {self.busiest_role}. Uncovered roles: "
            f"{len(self.uncovered_roles)}.\n"
        )


def _role(record: Mapping[str, Any]) -> str:
    role = record.get("role", record.get("owner_role"))
    return role.strip() if isinstance(role, str) and role.strip() else "unknown"


def role_load_report(
    failures: Iterable[Mapping[str, Any]],
    proposals: Iterable[Mapping[str, Any]],
) -> RoleLoadReport:
    """Fold failure and proposal counts by role into load measures."""
    failure_counts: dict[str, int] = {}
    proposal_counts: dict[str, int] = {}
    total_failures = 0
    total_proposals = 0
    for record in failures:
        if not isinstance(record, Mapping):
            raise ValueError("failures must be mappings")
        total_failures += 1
        role = _role(record)
        failure_counts[role] = failure_counts.get(role, 0) + 1
    for record in proposals:
        if not isinstance(record, Mapping):
            raise ValueError("proposals must be mappings")
        total_proposals += 1
        role = _role(record)
        proposal_counts[role] = proposal_counts.get(role, 0) + 1
    roles = tuple(sorted(
        (
            RoleLoad(role, failure_counts.get(role, 0), proposal_counts.get(role, 0))
            for role in set(failure_counts) | set(proposal_counts)
        ),
        key=lambda item: (-item.failures, item.role),
    ))
    return RoleLoadReport(total_failures, total_proposals, roles)
