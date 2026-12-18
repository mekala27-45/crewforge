"""Failure trend report by root cause, role, and token cost.

The improvement loop drafts a proposal for the dominant root cause.
That choice should be argued from the whole failure set, not the last
few runs: which causes dominate, which roles produce them, and where
the token spend on failed work concentrates. This report folds failure
dicts into a root cause by role matrix, cause shares, token totals
per cause, and the dominant cause with its margin over the runner up.

Failure detail text stays out. The report carries ids only in counts,
never the detail a failure log happened to contain.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class FailureTrendReport:
    """Root cause and role shape over one failure set."""

    total: int
    total_tokens: int
    by_cause: dict[str, int] = field(default_factory=dict)
    by_role: dict[str, int] = field(default_factory=dict)
    matrix: dict[str, dict[str, int]] = field(default_factory=dict)
    tokens_by_cause: dict[str, int] = field(default_factory=dict)

    @property
    def dominant_cause(self) -> str | None:
        if not self.by_cause:
            return None
        return max(self.by_cause, key=lambda cause: (self.by_cause[cause], cause))

    @property
    def dominant_share(self) -> float | None:
        cause = self.dominant_cause
        if cause is None or not self.total:
            return None
        return self.by_cause[cause] / self.total

    @property
    def dominant_margin(self) -> int | None:
        counts = sorted(self.by_cause.values(), reverse=True)
        if not counts:
            return None
        return counts[0] - (counts[1] if len(counts) > 1 else 0)

    def to_dict(self) -> dict:
        return {
            "total": self.total,
            "total_tokens": self.total_tokens,
            "by_cause": self.by_cause,
            "by_role": self.by_role,
            "matrix": self.matrix,
            "tokens_by_cause": self.tokens_by_cause,
            "dominant_cause": self.dominant_cause,
            "dominant_share": self.dominant_share,
            "dominant_margin": self.dominant_margin,
        }

    def to_markdown(self) -> str:
        share = self.dominant_share
        share_text = "n/a" if share is None else f"{share:.1%}"
        lines = [
            "## Failure trends",
            "",
            f"Failures: {self.total}. Tokens on failed work: {self.total_tokens}. "
            f"Dominant cause: {self.dominant_cause} ({share_text}).",
            "",
        ]
        for cause, count in sorted(self.by_cause.items(), key=lambda kv: -kv[1]):
            lines.append(f"- {cause}: {count}")
        return "\n".join(lines) + "\n"


def failure_trend_report(failures: Iterable[Mapping[str, Any]]) -> FailureTrendReport:
    """Fold failure dicts into cause, role, and token shape."""
    by_cause: dict[str, int] = {}
    by_role: dict[str, int] = {}
    matrix: dict[str, dict[str, int]] = {}
    tokens_by_cause: dict[str, int] = {}
    total = 0
    total_tokens = 0
    for row in failures:
        if not isinstance(row, Mapping):
            raise ValueError("failure rows must be mappings")
        total += 1
        cause = str(row.get("root_cause") or "unknown")
        role = str(row.get("role") or "unknown")
        tokens = row.get("tokens", 0)
        token_count = tokens if isinstance(tokens, int) and not isinstance(tokens, bool) else 0
        token_count = max(token_count, 0)
        total_tokens += token_count
        by_cause[cause] = by_cause.get(cause, 0) + 1
        by_role[role] = by_role.get(role, 0) + 1
        bucket = matrix.setdefault(cause, {})
        bucket[role] = bucket.get(role, 0) + 1
        tokens_by_cause[cause] = tokens_by_cause.get(cause, 0) + token_count
    return FailureTrendReport(
        total=total,
        total_tokens=total_tokens,
        by_cause=dict(sorted(by_cause.items())),
        by_role=dict(sorted(by_role.items())),
        matrix={k: dict(sorted(v.items())) for k, v in sorted(matrix.items())},
        tokens_by_cause=dict(sorted(tokens_by_cause.items())),
    )
