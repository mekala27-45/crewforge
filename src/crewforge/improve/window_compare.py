"""Window comparison report over loop failure counts.

Failure trends rank causes inside one window. Window comparison
asks whether the loop is winning: failure counts and keep rate
between two windows, with the causes that grew against the trend.

Counts are supplied per window as cause tallies. Equal length
windows are the caller responsibility, stated in the report inputs.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field


@dataclass(frozen=True)
class WindowCompareReport:
    """Failure movement between two loop windows."""

    before_failures: int
    after_failures: int
    change_share: float | None
    grown_causes: tuple[str, ...] = ()
    shrunk_causes: tuple[str, ...] = ()
    new_causes: tuple[str, ...] = ()
    resolved_causes: tuple[str, ...] = field(default_factory=tuple)

    @property
    def direction(self) -> str:
        if self.after_failures == self.before_failures:
            return "flat"
        return "improving" if self.after_failures < self.before_failures else "worsening"

    def to_dict(self) -> dict:
        return {
            "before_failures": self.before_failures,
            "after_failures": self.after_failures,
            "change_share": self.change_share,
            "direction": self.direction,
            "grown_causes": list(self.grown_causes),
            "shrunk_causes": list(self.shrunk_causes),
            "new_causes": list(self.new_causes),
            "resolved_causes": list(self.resolved_causes),
        }

    def to_markdown(self) -> str:
        return (
            "## Window comparison\n\n"
            f"Failures {self.before_failures} to {self.after_failures} "
            f"({self.direction}). Grown causes: {len(self.grown_causes)}. "
            f"Resolved causes: {len(self.resolved_causes)}.\n"
        )


def _clean(counts: Mapping[str, int], label: str) -> dict[str, int]:
    cleaned = {}
    for cause, count in counts.items():
        if isinstance(count, bool) or not isinstance(count, int) or count < 0:
            raise ValueError(f"{label} counts must be non negative integers")
        cleaned[str(cause)] = count
    return cleaned


def window_compare_report(
    before: Mapping[str, int],
    after: Mapping[str, int],
) -> WindowCompareReport:
    """Compare failure cause tallies between two windows."""
    before_counts = _clean(before, "before")
    after_counts = _clean(after, "after")
    before_total = sum(before_counts.values())
    after_total = sum(after_counts.values())
    grown = []
    shrunk = []
    for cause in set(before_counts) & set(after_counts):
        if after_counts[cause] > before_counts[cause]:
            grown.append(cause)
        elif after_counts[cause] < before_counts[cause]:
            shrunk.append(cause)
    return WindowCompareReport(
        before_failures=before_total,
        after_failures=after_total,
        change_share=(
            (after_total - before_total) / before_total if before_total else None
        ),
        grown_causes=tuple(sorted(grown)),
        shrunk_causes=tuple(sorted(shrunk)),
        new_causes=tuple(sorted(set(after_counts) - set(before_counts))),
        resolved_causes=tuple(sorted(set(before_counts) - set(after_counts))),
    )
