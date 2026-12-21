"""Replay case coverage report over failure root causes.

Replay verdicts are only as broad as the case set. A root cause
with failures but no replay cases can be fixed blind and promoted
unmeasured. This report compares failure causes against replay case
causes and names uncovered causes and cases covering causes with no
recent failures.

Causes are labels as recorded. A renamed cause reads as one
uncovered cause and one stale case set.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class CaseCoverageReport:
    """Failure cause coverage by replay cases."""

    failure_causes: int
    case_causes: int
    uncovered_causes: tuple[str, ...] = ()
    stale_case_causes: tuple[str, ...] = ()
    failures_by_cause: dict[str, int] = field(default_factory=dict)
    cases_by_cause: dict[str, int] = field(default_factory=dict)

    @property
    def coverage_share(self) -> float | None:
        if not self.failure_causes:
            return None
        covered = self.failure_causes - len(self.uncovered_causes)
        return covered / self.failure_causes

    def to_dict(self) -> dict:
        return {
            "failure_causes": self.failure_causes,
            "case_causes": self.case_causes,
            "uncovered_causes": list(self.uncovered_causes),
            "stale_case_causes": list(self.stale_case_causes),
            "coverage_share": self.coverage_share,
            "failures_by_cause": self.failures_by_cause,
            "cases_by_cause": self.cases_by_cause,
        }

    def to_markdown(self) -> str:
        return (
            "## Replay case coverage\n\n"
            f"Failure causes: {self.failure_causes}. Uncovered: "
            f"{len(self.uncovered_causes)}. Stale case causes: "
            f"{len(self.stale_case_causes)}.\n"
        )


def _counts(records: Iterable[Mapping[str, Any]], label: str) -> dict[str, int]:
    counts: dict[str, int] = {}
    for record in records:
        if not isinstance(record, Mapping):
            raise ValueError(f"{label} must be mappings")
        cause = record.get("root_cause", record.get("cause"))
        key = cause.strip() if isinstance(cause, str) and cause.strip() else "unknown"
        counts[key] = counts.get(key, 0) + 1
    return counts


def case_coverage_report(
    failures: Iterable[Mapping[str, Any]],
    cases: Iterable[Mapping[str, Any]],
) -> CaseCoverageReport:
    """Compare failure causes with replay case causes."""
    failure_counts = _counts(failures, "failures")
    case_counts = _counts(cases, "cases")
    return CaseCoverageReport(
        failure_causes=len(failure_counts),
        case_causes=len(case_counts),
        uncovered_causes=tuple(sorted(set(failure_counts) - set(case_counts))),
        stale_case_causes=tuple(sorted(set(case_counts) - set(failure_counts))),
        failures_by_cause=dict(sorted(failure_counts.items())),
        cases_by_cause=dict(sorted(case_counts.items())),
    )
