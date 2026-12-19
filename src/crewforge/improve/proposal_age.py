"""Proposal age report over the improvement queue.

A proposal drafted against last month failure mix can win replay on
stale cases and promote a fix for a problem that moved. Age is the
cheap staleness signal: how long each open proposal has waited, the
oldest open proposals, and the share past a freshness window.

Timestamps are read as epoch seconds or ISO text. Proposals without
a readable timestamp count as undated, never as fresh.
"""

from __future__ import annotations

import math
import statistics
import time
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

SECONDS_PER_DAY = 86_400.0
OPEN_STATES = frozenset({"open", "pending", "queued", "draft", "proposed"})


@dataclass(frozen=True)
class ProposalAgeReport:
    """Waiting time shape across open proposals."""

    open_proposals: int
    undated: int
    stale: tuple[str, ...] = ()
    median_age_days: float | None = None
    oldest: tuple[tuple[str, float], ...] = field(default_factory=tuple)
    window_days: float = 14.0

    @property
    def stale_share(self) -> float | None:
        dated = self.open_proposals - self.undated
        if not dated:
            return None
        return len(self.stale) / dated

    def to_dict(self) -> dict:
        return {
            "open_proposals": self.open_proposals,
            "undated": self.undated,
            "stale": list(self.stale),
            "stale_share": self.stale_share,
            "median_age_days": self.median_age_days,
            "oldest": [list(pair) for pair in self.oldest],
            "window_days": self.window_days,
        }

    def to_markdown(self) -> str:
        return (
            "## Proposal age\n\n"
            f"Open proposals: {self.open_proposals}. Undated: {self.undated}. "
            f"Stale past {self.window_days:g} days: {len(self.stale)}.\n"
        )


def _epoch(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int | float):
        number = float(value)
        return number if math.isfinite(number) else None
    if isinstance(value, str) and value.strip():
        try:
            parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        except ValueError:
            return None
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=UTC)
        return parsed.timestamp()
    return None


def proposal_age_report(
    proposals: Iterable[Mapping[str, Any]],
    *,
    now: float | None = None,
    window_days: float = 14.0,
    oldest_limit: int = 5,
) -> ProposalAgeReport:
    """Fold open proposal timestamps into age and staleness measures."""
    if window_days <= 0:
        raise ValueError("window_days must be positive")
    moment = time.time() if now is None else float(now)
    ages: list[tuple[str, float]] = []
    open_count = 0
    undated = 0
    for proposal in proposals:
        if not isinstance(proposal, Mapping):
            raise ValueError("proposals must be mappings")
        state = proposal.get("state", proposal.get("status", "open"))
        if isinstance(state, str) and state.strip().lower() not in OPEN_STATES:
            continue
        open_count += 1
        stamp = _epoch(proposal.get("created_at", proposal.get("proposed_at")))
        if stamp is None:
            undated += 1
            continue
        identifier = proposal.get("proposal_id", proposal.get("id"))
        age_days = max((moment - stamp) / SECONDS_PER_DAY, 0.0)
        ages.append((str(identifier) if identifier is not None else "unknown", age_days))
    ages.sort(key=lambda pair: -pair[1])
    return ProposalAgeReport(
        open_proposals=open_count,
        undated=undated,
        stale=tuple(sorted(name for name, age in ages if age > window_days)),
        median_age_days=statistics.median([age for _, age in ages]) if ages else None,
        oldest=tuple(ages[:oldest_limit]),
        window_days=float(window_days),
    )
