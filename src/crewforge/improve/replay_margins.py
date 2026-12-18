"""Replay margin report over proposal replay verdicts.

A replay verdict is eligible or not. The margin behind it decides how
much to trust that verdict: a proposal that cleared the gate by a
hair and one that cleared it by a mile get the same word in the log.
This report reads replay report dicts keyed by proposal and names
near threshold verdicts, clear wins, and clear losses, with token
change next to each margin.

A near threshold eligible proposal is the one forward validation
should watch first, because small live drift flips its story.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class ReplayMargin:
    """One proposal replay verdict with its margin."""

    proposal_id: str
    eligible: bool
    mean_gain: float | None
    token_change_ratio: float | None
    regressions: int
    safety_failures: int
    band: str

    def to_dict(self) -> dict:
        return {
            "proposal_id": self.proposal_id,
            "eligible": self.eligible,
            "mean_gain": self.mean_gain,
            "token_change_ratio": self.token_change_ratio,
            "regressions": self.regressions,
            "safety_failures": self.safety_failures,
            "band": self.band,
        }


@dataclass(frozen=True)
class ReplayMarginReport:
    """Margin bands over every replayed proposal."""

    margins: tuple[ReplayMargin, ...] = field(default_factory=tuple)

    def by_band(self, band: str) -> tuple[str, ...]:
        return tuple(m.proposal_id for m in self.margins if m.band == band)

    @property
    def watch_first(self) -> tuple[str, ...]:
        return self.by_band("near_threshold")

    def to_dict(self) -> dict:
        return {
            "proposal_count": len(self.margins),
            "near_threshold": list(self.by_band("near_threshold")),
            "clear_win": list(self.by_band("clear_win")),
            "clear_loss": list(self.by_band("clear_loss")),
            "blocked": list(self.by_band("blocked")),
            "margins": [margin.to_dict() for margin in self.margins],
        }

    def to_markdown(self) -> str:
        lines = [
            "## Replay margins",
            "",
            f"Proposals: {len(self.margins)}. "
            f"Near threshold: {len(self.by_band('near_threshold'))}. "
            f"Clear wins: {len(self.by_band('clear_win'))}. "
            f"Blocked: {len(self.by_band('blocked'))}.",
        ]
        for proposal_id in self.watch_first:
            lines.append(f"- watch first: {proposal_id}")
        return "\n".join(lines) + "\n"


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return float(value)


def _count(value: Any) -> int:
    return len(value) if isinstance(value, list) else 0


def replay_margin_report(
    reports: Mapping[str, Mapping[str, Any]],
    *,
    near_threshold_gain: float = 0.05,
) -> ReplayMarginReport:
    """Band replay verdicts by margin, blocking failures first."""
    if near_threshold_gain < 0:
        raise ValueError("near_threshold_gain must not be negative")
    margins: list[ReplayMargin] = []
    for proposal_id in sorted(reports):
        report = reports[proposal_id]
        if not isinstance(report, Mapping):
            raise ValueError("replay reports must be mappings")
        eligible = bool(report.get("eligible"))
        gain = _number(report.get("mean_gain"))
        regressions = _count(report.get("regressions"))
        safety = _count(report.get("safety_failures"))
        if safety or regressions:
            band = "blocked"
        elif gain is None:
            band = "unknown"
        elif abs(gain) <= near_threshold_gain:
            band = "near_threshold"
        elif gain > 0:
            band = "clear_win"
        else:
            band = "clear_loss"
        margins.append(ReplayMargin(
            proposal_id=str(proposal_id),
            eligible=eligible,
            mean_gain=gain,
            token_change_ratio=_number(report.get("token_change_ratio")),
            regressions=regressions,
            safety_failures=safety,
            band=band,
        ))
    margins.sort(key=lambda m: (abs(m.mean_gain) if m.mean_gain is not None else 9e9, m.proposal_id))
    return ReplayMarginReport(tuple(margins))
