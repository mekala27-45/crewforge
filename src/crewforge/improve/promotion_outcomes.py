"""Promotion outcome report over forward validation records.

Replay eligibility decides what gets promoted. Forward validation
decides whether promotion was right. This report folds forward
outcomes into kept and rolled back counts, rollback reasons, and the
keep rate, so the promotion gate is judged on live results instead
of replay wins.

Outcomes are read as recorded. A promotion still inside its forward
window counts as pending, never as kept.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

KEPT = frozenset({"kept", "confirmed", "promoted"})
ROLLED_BACK = frozenset({"rolled_back", "reverted", "rejected_live"})
PENDING = frozenset({"pending", "validating", "open"})


@dataclass(frozen=True)
class PromotionOutcomeReport:
    """Forward validation outcome shape across promotions."""

    promotions: int
    kept: int
    rolled_back: int
    pending: int
    rollback_reasons: dict[str, int] = field(default_factory=dict)
    unknown_outcomes: tuple[str, ...] = ()

    @property
    def keep_rate(self) -> float | None:
        decided = self.kept + self.rolled_back
        if not decided:
            return None
        return self.kept / decided

    def to_dict(self) -> dict:
        return {
            "promotions": self.promotions,
            "kept": self.kept,
            "rolled_back": self.rolled_back,
            "pending": self.pending,
            "keep_rate": self.keep_rate,
            "rollback_reasons": self.rollback_reasons,
            "unknown_outcomes": list(self.unknown_outcomes),
        }

    def to_markdown(self) -> str:
        rate = self.keep_rate
        rate_text = "n/a" if rate is None else f"{rate:.1%}"
        return (
            "## Promotion outcomes\n\n"
            f"Promotions: {self.promotions}. Kept: {self.kept}. "
            f"Rolled back: {self.rolled_back}. Pending: {self.pending}. "
            f"Keep rate: {rate_text}.\n"
        )


def promotion_outcome_report(
    records: Iterable[Mapping[str, Any]],
) -> PromotionOutcomeReport:
    """Fold forward validation records into outcome measures."""
    kept = rolled = pending = total = 0
    reasons: dict[str, int] = {}
    unknown: set[str] = set()
    for record in records:
        if not isinstance(record, Mapping):
            raise ValueError("records must be mappings")
        total += 1
        outcome = record.get("outcome", record.get("state", record.get("status")))
        label = outcome.strip().lower() if isinstance(outcome, str) else ""
        if label in KEPT:
            kept += 1
        elif label in ROLLED_BACK:
            rolled += 1
            reason = record.get("reason", record.get("rollback_reason"))
            key = reason.strip() if isinstance(reason, str) and reason.strip() else "unspecified"
            reasons[key] = reasons.get(key, 0) + 1
        elif label in PENDING:
            pending += 1
        elif label:
            unknown.add(label)
    return PromotionOutcomeReport(
        promotions=total,
        kept=kept,
        rolled_back=rolled,
        pending=pending,
        rollback_reasons=dict(sorted(reasons.items())),
        unknown_outcomes=tuple(sorted(unknown)),
    )
