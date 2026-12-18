"""Replay evaluation for proposed workflow changes.

A change earns promotion by replaying saved cases, not by sounding
plausible. Replay compares baseline and candidate scores on the same
cases, counts regressions case by case instead of hiding them inside a
mean, and treats token cost as a constraint: a quality gain bought with
an unbounded token increase is not an improvement a team can afford.
Any safety failure in replay blocks promotion outright.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ReplayCase:
    """One saved case scored under the baseline and the candidate."""

    case_id: str
    baseline_score: float
    candidate_score: float
    baseline_tokens: int = 0
    candidate_tokens: int = 0
    safety_ok: bool = True

    def __post_init__(self) -> None:
        for name, value in (
            ("baseline_score", self.baseline_score),
            ("candidate_score", self.candidate_score),
        ):
            if not 0.0 <= value <= 1.0:
                raise ValueError(f"{name} must be between 0 and 1")
        if self.baseline_tokens < 0 or self.candidate_tokens < 0:
            raise ValueError("token counts must not be negative")

    @property
    def gain(self) -> float:
        return self.candidate_score - self.baseline_score

    @property
    def is_regression(self) -> bool:
        return self.gain < 0


@dataclass(frozen=True)
class ReplayReport:
    """Measured replay outcome with the reasons behind the decision."""

    cases: int
    mean_baseline: float
    mean_candidate: float
    mean_gain: float
    regressions: tuple[str, ...]
    safety_failures: tuple[str, ...]
    token_change_ratio: float
    eligible: bool
    reasons: tuple[str, ...]

    def to_dict(self) -> dict:
        return {
            "cases": self.cases,
            "mean_baseline": round(self.mean_baseline, 4),
            "mean_candidate": round(self.mean_candidate, 4),
            "mean_gain": round(self.mean_gain, 4),
            "regressions": list(self.regressions),
            "safety_failures": list(self.safety_failures),
            "token_change_ratio": round(self.token_change_ratio, 4),
            "eligible": self.eligible,
            "reasons": list(self.reasons),
        }


def evaluate_replay(
    cases: list[ReplayCase],
    *,
    min_cases: int = 5,
    min_mean_gain: float = 0.02,
    max_regressions: int = 0,
    max_token_increase_ratio: float = 0.25,
) -> ReplayReport:
    """Score a candidate change against its baseline on saved cases."""
    if min_cases < 1:
        raise ValueError("min_cases must be at least 1")
    ids = [case.case_id for case in cases]
    if len(set(ids)) != len(ids):
        raise ValueError("duplicate replay case_id")

    reasons: list[str] = []
    if len(cases) < min_cases:
        reasons.append(f"only {len(cases)} replay cases, need at least {min_cases}")

    count = len(cases)
    mean_baseline = sum(c.baseline_score for c in cases) / count if count else 0.0
    mean_candidate = sum(c.candidate_score for c in cases) / count if count else 0.0
    mean_gain = mean_candidate - mean_baseline
    if count and mean_gain < min_mean_gain:
        reasons.append(f"mean gain {mean_gain:.4f} below required {min_mean_gain:.4f}")

    regressions = tuple(c.case_id for c in cases if c.is_regression)
    if len(regressions) > max_regressions:
        reasons.append(
            f"{len(regressions)} regressed cases exceed allowance of {max_regressions}"
        )

    safety_failures = tuple(c.case_id for c in cases if not c.safety_ok)
    if safety_failures:
        reasons.append(f"safety failures in replay: {', '.join(safety_failures)}")

    baseline_tokens = sum(c.baseline_tokens for c in cases)
    candidate_tokens = sum(c.candidate_tokens for c in cases)
    if baseline_tokens > 0:
        token_change_ratio = (candidate_tokens - baseline_tokens) / baseline_tokens
    else:
        token_change_ratio = 0.0 if candidate_tokens == 0 else float("inf")
    if token_change_ratio > max_token_increase_ratio:
        reasons.append(
            f"token increase ratio {token_change_ratio:.4f} above limit "
            f"{max_token_increase_ratio:.4f}"
        )

    eligible = not reasons
    if eligible:
        reasons.append("replay passed gain, regression, safety, and token checks")
    return ReplayReport(
        cases=count,
        mean_baseline=mean_baseline,
        mean_candidate=mean_candidate,
        mean_gain=mean_gain,
        regressions=regressions,
        safety_failures=safety_failures,
        token_change_ratio=token_change_ratio,
        eligible=eligible,
        reasons=tuple(reasons),
    )
