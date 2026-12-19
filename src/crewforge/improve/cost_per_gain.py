"""Cost per gain report over replay verdicts.

A proposal that wins replay by a hair while doubling token spend is
a regression wearing a promotion badge. Replay margins band the
gain. This report prices it: token change per unit of mean gain for
eligible proposals, the spend heavy winners, and the proposals that
win while saving tokens, which are the safest promotions in the
queue.

Ineligible proposals are counted apart. Pricing a blocked proposal
invites promoting it for the price.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class PricedProposal:
    """One eligible proposal with its token price per gain."""

    proposal_id: str
    mean_gain: float
    token_change: int
    tokens_per_gain: float | None

    def to_dict(self) -> dict:
        return {
            "proposal_id": self.proposal_id,
            "mean_gain": self.mean_gain,
            "token_change": self.token_change,
            "tokens_per_gain": self.tokens_per_gain,
        }


@dataclass(frozen=True)
class CostPerGainReport:
    """Token price shape across eligible proposals."""

    eligible: int
    ineligible: int
    priced: tuple[PricedProposal, ...] = field(default_factory=tuple)

    @property
    def saving_winners(self) -> tuple[str, ...]:
        return tuple(p.proposal_id for p in self.priced if p.token_change < 0)

    @property
    def spend_heavy(self) -> tuple[str, ...]:
        priced = [p for p in self.priced if p.tokens_per_gain is not None]
        if len(priced) < 2:
            return ()
        costs = sorted(p.tokens_per_gain for p in priced if p.tokens_per_gain)
        median = costs[len(costs) // 2]
        return tuple(
            p.proposal_id for p in priced
            if p.tokens_per_gain is not None and p.tokens_per_gain > 2 * median
        )

    def to_dict(self) -> dict:
        return {
            "eligible": self.eligible,
            "ineligible": self.ineligible,
            "saving_winners": list(self.saving_winners),
            "spend_heavy": list(self.spend_heavy),
            "priced": [p.to_dict() for p in self.priced],
        }

    def to_markdown(self) -> str:
        return (
            "## Cost per gain\n\n"
            f"Eligible: {self.eligible}. Ineligible: {self.ineligible}. "
            f"Saving winners: {len(self.saving_winners)}. "
            f"Spend heavy: {len(self.spend_heavy)}.\n"
        )


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    number = float(value)
    return number if math.isfinite(number) else None


def cost_per_gain_report(
    verdicts: Iterable[Mapping[str, Any]],
) -> CostPerGainReport:
    """Price eligible replay verdicts by token change per mean gain."""
    priced: list[PricedProposal] = []
    ineligible = 0
    for verdict in verdicts:
        if not isinstance(verdict, Mapping):
            raise ValueError("verdicts must be mappings")
        if verdict.get("eligible") is not True:
            ineligible += 1
            continue
        proposal_id = str(verdict.get("proposal_id", "unknown"))
        gain = _number(verdict.get("mean_gain"))
        tokens = verdict.get("token_change")
        token_change = tokens if isinstance(tokens, int) and not isinstance(tokens, bool) else 0
        mean_gain = gain if gain is not None else 0.0
        per_gain = token_change / mean_gain if mean_gain > 0 else None
        priced.append(PricedProposal(proposal_id, mean_gain, token_change, per_gain))
    priced.sort(key=lambda p: (p.tokens_per_gain is None, p.tokens_per_gain or 0.0))
    return CostPerGainReport(len(priced), ineligible, tuple(priced))
