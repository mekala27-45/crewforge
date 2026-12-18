"""Failure intake and root cause classification for the improvement loop.

Teams running multi agent workflows collect failures faster than they can
review them. Intake here normalizes each failure, redacts secret shaped
values before anything is stored, and classifies the likely root cause
with deterministic signals so the same failure always lands in the same
bucket. Classification is a triage aid, not a verdict. A person still
reviews the proposal that comes out of it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

_SECRET_PATTERNS = (
    re.compile(r"sk-[A-Za-z0-9_-]{8,}"),
    re.compile(r"gh[pousr]_[A-Za-z0-9]{8,}"),
    re.compile(r"AKIA[0-9A-Z]{12,}"),
    re.compile(r"(?i)bearer\s+[A-Za-z0-9._-]{8,}"),
    re.compile(r"(?i)(api[_-]?key|password|secret|token)\s*[:=]\s*\S+"),
)

# Ordered so specific causes win over broad ones. A timeout during a tool
# call is a timeout first, not a tool choice problem.
_SIGNALS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("timeout", ("timeout", "timed out", "deadline exceeded", "too slow")),
    (
        "tool_policy",
        ("denied", "not allowlisted", "approval required", "blocked by policy", "permission"),
    ),
    (
        "missing_context",
        ("missing context", "not provided", "unknown file", "no such", "stale", "outdated"),
    ),
    ("wrong_tool", ("wrong tool", "should have used", "instead of calling", "misrouted")),
    ("format", ("invalid json", "schema", "parse error", "malformed", "missing field")),
    ("quality", ("incorrect", "incomplete", "hallucinated", "unsupported claim", "low quality")),
)

ROOT_CAUSES = tuple(name for name, _ in _SIGNALS) + ("unknown",)


def redact(text: str) -> str:
    """Replace secret shaped values with a fixed marker."""
    cleaned = text
    for pattern in _SECRET_PATTERNS:
        cleaned = pattern.sub("[redacted]", cleaned)
    return cleaned


def classify_failure(detail: str, kind: str = "") -> str:
    """Return the root cause bucket for one failure detail."""
    haystack = f"{kind} {detail}".lower()
    for cause, signals in _SIGNALS:
        if any(signal in haystack for signal in signals):
            return cause
    return "unknown"


@dataclass(frozen=True)
class FailureRecord:
    """One normalized failure from a workflow run."""

    failure_id: str
    task: str
    role: str
    detail: str
    tokens: int = 0
    root_cause: str = field(default="unknown")

    @classmethod
    def create(
        cls,
        failure_id: str,
        task: str,
        role: str,
        detail: str,
        *,
        kind: str = "",
        tokens: int = 0,
    ) -> "FailureRecord":
        if not failure_id.strip():
            raise ValueError("failure_id is required")
        if tokens < 0:
            raise ValueError("tokens must not be negative")
        return cls(
            failure_id=failure_id.strip(),
            task=redact(task.strip()),
            role=role.strip() or "unknown",
            detail=redact(detail.strip()),
            tokens=tokens,
            root_cause=classify_failure(detail, kind),
        )

    def to_dict(self) -> dict:
        return {
            "failure_id": self.failure_id,
            "task": self.task,
            "role": self.role,
            "detail": self.detail,
            "tokens": self.tokens,
            "root_cause": self.root_cause,
        }


class FailureStore:
    """In memory failure intake with duplicate protection and summaries."""

    def __init__(self) -> None:
        self._records: dict[str, FailureRecord] = {}

    def add(self, record: FailureRecord) -> FailureRecord:
        if record.failure_id in self._records:
            raise ValueError(f"duplicate failure_id: {record.failure_id}")
        self._records[record.failure_id] = record
        return record

    def ingest(self, rows: list[dict]) -> list[FailureRecord]:
        added = []
        for row in rows:
            added.append(
                self.add(
                    FailureRecord.create(
                        str(row.get("failure_id", "")),
                        str(row.get("task", "")),
                        str(row.get("role", "")),
                        str(row.get("detail", "")),
                        kind=str(row.get("kind", "")),
                        tokens=int(row.get("tokens", 0)),
                    )
                )
            )
        return added

    def by_root_cause(self, root_cause: str) -> list[FailureRecord]:
        return [r for r in self._records.values() if r.root_cause == root_cause]

    def summary(self) -> dict:
        counts: dict[str, int] = {}
        tokens: dict[str, int] = {}
        for record in self._records.values():
            counts[record.root_cause] = counts.get(record.root_cause, 0) + 1
            tokens[record.root_cause] = tokens.get(record.root_cause, 0) + record.tokens
        ranked = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
        return {
            "total": len(self._records),
            "by_root_cause": dict(ranked),
            "tokens_by_root_cause": {cause: tokens[cause] for cause, _ in ranked},
            "dominant_root_cause": ranked[0][0] if ranked else None,
        }

    def __len__(self) -> int:
        return len(self._records)
