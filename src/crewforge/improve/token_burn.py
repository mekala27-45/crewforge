"""Token burn report over loop run records.

The loop spends tokens to save tokens. Burn by role and outcome
shows whether spend concentrates where failures are or where the
loop is comfortable. This report folds run token counts into totals
by role, burn per kept promotion where outcomes are supplied, and
the most expensive runs.

Tokens are recorded totals. Price conversion stays outside, because
rates change and counts do not.
"""

from __future__ import annotations

import statistics
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class TokenBurnReport:
    """Token spend shape across loop runs."""

    runs: int
    total_tokens: int
    by_role: dict[str, int] = field(default_factory=dict)
    median_run_tokens: float | None = None
    most_expensive: tuple[tuple[str, int], ...] = ()

    @property
    def busiest_role(self) -> str | None:
        if not self.by_role:
            return None
        return max(self.by_role, key=lambda role: (self.by_role[role], role))

    def tokens_per_kept(self, kept_promotions: int) -> float | None:
        if kept_promotions <= 0:
            return None
        return self.total_tokens / kept_promotions

    def to_dict(self) -> dict:
        return {
            "runs": self.runs,
            "total_tokens": self.total_tokens,
            "by_role": self.by_role,
            "busiest_role": self.busiest_role,
            "median_run_tokens": self.median_run_tokens,
            "most_expensive": [list(pair) for pair in self.most_expensive],
        }

    def to_markdown(self) -> str:
        return (
            "## Token burn\n\n"
            f"Runs: {self.runs}. Total tokens: {self.total_tokens}. "
            f"Busiest role: {self.busiest_role}.\n"
        )


def token_burn_report(
    runs: Iterable[Mapping[str, Any]],
    *,
    expensive_limit: int = 5,
) -> TokenBurnReport:
    """Fold run token counts into burn measures by role."""
    by_role: dict[str, int] = {}
    totals: list[int] = []
    named: list[tuple[str, int]] = []
    total_runs = 0
    for run in runs:
        if not isinstance(run, Mapping):
            raise ValueError("runs must be mappings")
        tokens = run.get("tokens", run.get("token_count"))
        if isinstance(tokens, bool) or not isinstance(tokens, int) or tokens < 0:
            raise ValueError("runs need a non negative token count")
        total_runs += 1
        totals.append(tokens)
        role = run.get("role")
        label = role.strip() if isinstance(role, str) and role.strip() else "unknown"
        by_role[label] = by_role.get(label, 0) + tokens
        identifier = run.get("run_id", run.get("id"))
        named.append((str(identifier) if identifier is not None else "unknown", tokens))
    named.sort(key=lambda pair: -pair[1])
    return TokenBurnReport(
        runs=total_runs,
        total_tokens=sum(totals),
        by_role=dict(sorted(by_role.items())),
        median_run_tokens=statistics.median(totals) if totals else None,
        most_expensive=tuple(named[:expensive_limit]),
    )
