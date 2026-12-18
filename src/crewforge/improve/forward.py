"""Forward validation after promotion.

Replay proves a change helped on saved cases. It does not prove the
change helps on live work. Forward validation watches the failure rate
and token cost after promotion against the pre promotion baseline and
recommends keeping, watching, or rolling back the change. The decision
stays with a person. This module makes the evidence explicit, including
when there is not enough live data to judge yet.
"""

from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class WindowStats:
    """Failure and cost counts for one observation window."""

    runs: int
    failures: int
    tokens: int = 0

    def __post_init__(self) -> None:
        if self.runs < 0 or self.failures < 0 or self.tokens < 0:
            raise ValueError("window counts must not be negative")
        if self.failures > self.runs:
            raise ValueError("failures cannot exceed runs")

    @property
    def failure_rate(self) -> float:
        return self.failures / self.runs if self.runs else 0.0

    @property
    def tokens_per_run(self) -> float:
        return self.tokens / self.runs if self.runs else 0.0


def _wilson_interval(successes: int, total: int, z: float = 1.959963984540054) -> tuple[float, float]:
    if total == 0:
        return (0.0, 1.0)
    rate = successes / total
    denominator = 1 + z * z / total
    center = (rate + z * z / (2 * total)) / denominator
    margin = z * math.sqrt(rate * (1 - rate) / total + z * z / (4 * total * total)) / denominator
    return (max(0.0, center - margin), min(1.0, center + margin))


@dataclass(frozen=True)
class ForwardReport:
    """Keep, watch, or rollback recommendation with measured evidence."""

    recommendation: str
    baseline_failure_rate: float
    live_failure_rate: float
    live_interval: tuple[float, float]
    token_change_ratio: float
    reasons: tuple[str, ...]

    def to_dict(self) -> dict:
        return {
            "recommendation": self.recommendation,
            "baseline_failure_rate": round(self.baseline_failure_rate, 4),
            "live_failure_rate": round(self.live_failure_rate, 4),
            "live_interval": [round(v, 4) for v in self.live_interval],
            "token_change_ratio": round(self.token_change_ratio, 4),
            "reasons": list(self.reasons),
        }


def forward_validate(
    baseline: WindowStats,
    live: WindowStats,
    *,
    min_live_runs: int = 30,
    max_failure_rate_increase: float = 0.02,
    max_token_increase_ratio: float = 0.25,
) -> ForwardReport:
    """Compare live behavior after promotion with the baseline window."""
    if min_live_runs < 1:
        raise ValueError("min_live_runs must be at least 1")
    if baseline.runs == 0:
        raise ValueError("baseline window needs at least one run")

    interval = _wilson_interval(live.failures, live.runs)
    if baseline.tokens_per_run > 0:
        token_ratio = (live.tokens_per_run - baseline.tokens_per_run) / baseline.tokens_per_run
    else:
        token_ratio = 0.0 if live.tokens_per_run == 0 else float("inf")

    reasons: list[str] = []
    if live.runs < min_live_runs:
        reasons.append(f"only {live.runs} live runs, need at least {min_live_runs} to judge")
        return ForwardReport(
            "watch", baseline.failure_rate, live.failure_rate, interval, token_ratio,
            tuple(reasons),
        )

    # Rollback when even the optimistic end of the live interval is worse
    # than the baseline by more than the allowance. That keeps small
    # samples from triggering a rollback on noise.
    if interval[0] > baseline.failure_rate + max_failure_rate_increase:
        reasons.append(
            "live failure rate interval sits above the baseline plus allowance"
        )
        return ForwardReport(
            "rollback", baseline.failure_rate, live.failure_rate, interval, token_ratio,
            tuple(reasons),
        )
    if token_ratio > max_token_increase_ratio and live.failure_rate >= baseline.failure_rate:
        reasons.append("token cost rose past the limit with no failure rate improvement")
        return ForwardReport(
            "rollback", baseline.failure_rate, live.failure_rate, interval, token_ratio,
            tuple(reasons),
        )
    if live.failure_rate > baseline.failure_rate + max_failure_rate_increase:
        reasons.append("live failure rate is above the allowance but the interval overlaps it")
        return ForwardReport(
            "watch", baseline.failure_rate, live.failure_rate, interval, token_ratio,
            tuple(reasons),
        )
    reasons.append("live failure rate and token cost stay inside the allowances")
    return ForwardReport(
        "keep", baseline.failure_rate, live.failure_rate, interval, token_ratio, tuple(reasons)
    )
