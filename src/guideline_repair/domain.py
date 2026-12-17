"""Core value objects shared by the analysers, ranker, repair loop and reports."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from dataclasses import asdict, dataclass, field
from enum import StrEnum
from typing import Any


class Language(StrEnum):
    PYTHON = "python"
    JAVASCRIPT = "javascript"


LANGUAGE_BY_SUFFIX = {
    ".py": Language.PYTHON,
    ".js": Language.JAVASCRIPT,
    ".mjs": Language.JAVASCRIPT,
    ".cjs": Language.JAVASCRIPT,
    ".jsx": Language.JAVASCRIPT,
}

MODULE_SYMBOL = "<module>"


@dataclass(frozen=True)
class Finding:
    """One guideline violation reported by an analyser."""

    tool: str
    rule_id: str
    message: str
    path: str
    line: int
    severity: str = "MINOR"
    symbol: str = MODULE_SYMBOL
    end_line: int | None = None
    column: int | None = None

    @property
    def key(self) -> tuple[str, str, str]:
        """Identity that survives line-number shifts, as in label mining."""
        return (self.rule_id, self.path, self.symbol)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class RankedFinding:
    """A finding with the trained model's probability that it merits action."""

    finding: Finding
    priority: float

    def to_dict(self) -> dict[str, Any]:
        return {**self.finding.to_dict(), "priority": round(self.priority, 4)}


@dataclass(frozen=True)
class FindingDelta:
    """Before/after comparison of two analyser runs on the same file."""

    fixed: tuple[Finding, ...]
    introduced: tuple[Finding, ...]
    remaining: tuple[Finding, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "fixed": [item.to_dict() for item in self.fixed],
            "introduced": [item.to_dict() for item in self.introduced],
            "remaining": [item.to_dict() for item in self.remaining],
        }


def _take_by_key(findings: Iterable[Finding]) -> dict[tuple[str, str, str], list[Finding]]:
    grouped: dict[tuple[str, str, str], list[Finding]] = {}
    for finding in sorted(findings, key=lambda item: item.line):
        grouped.setdefault(finding.key, []).append(finding)
    return grouped


def compare_findings(before: Iterable[Finding], after: Iterable[Finding]) -> FindingDelta:
    """Multiset comparison keyed on (rule, file, symbol), not on line numbers.

    Line numbers shift whenever a repair adds or removes lines, so comparing on
    them would report every finding below an edit as both fixed and introduced.
    """
    before_groups = _take_by_key(before)
    after_groups = _take_by_key(after)
    fixed: list[Finding] = []
    introduced: list[Finding] = []
    remaining: list[Finding] = []
    for key in before_groups.keys() | after_groups.keys():
        old_items = before_groups.get(key, [])
        new_items = after_groups.get(key, [])
        shared = min(len(old_items), len(new_items))
        remaining.extend(new_items[:shared])
        fixed.extend(old_items[shared:])
        introduced.extend(new_items[shared:])
    order = lambda item: (item.path, item.line, item.rule_id)  # noqa: E731
    return FindingDelta(
        fixed=tuple(sorted(fixed, key=order)),
        introduced=tuple(sorted(introduced, key=order)),
        remaining=tuple(sorted(remaining, key=order)),
    )


@dataclass(frozen=True)
class VerificationResult:
    """Outcome of the deterministic gate a candidate patch must pass."""

    accepted: bool
    stage: str
    detail: str = ""
    delta: FindingDelta | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "accepted": self.accepted,
            "stage": self.stage,
            "detail": self.detail,
            "delta": self.delta.to_dict() if self.delta else None,
        }


@dataclass
class LlmUsage:
    """Token and call counters for one or more model calls."""

    calls: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    seconds: float = 0.0

    def add(self, other: LlmUsage) -> None:
        self.calls += other.calls
        self.prompt_tokens += other.prompt_tokens
        self.completion_tokens += other.completion_tokens
        self.seconds += other.seconds

    @property
    def total_tokens(self) -> int:
        return self.prompt_tokens + self.completion_tokens


@dataclass
class FileRepairOutcome:
    """Everything that happened to one file during a repair run."""

    path: str
    language: str
    status: str
    findings_before: list[Finding] = field(default_factory=list)
    selected: list[RankedFinding] = field(default_factory=list)
    delta: FindingDelta | None = None
    attempts: int = 0
    rejection_stages: list[str] = field(default_factory=list)
    usage: LlmUsage = field(default_factory=LlmUsage)
    wall_seconds: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "language": self.language,
            "status": self.status,
            "findings_before": [item.to_dict() for item in self.findings_before],
            "selected": [item.to_dict() for item in self.selected],
            "delta": self.delta.to_dict() if self.delta else None,
            "attempts": self.attempts,
            "rejection_stages": self.rejection_stages,
            "usage": asdict(self.usage),
            "wall_seconds": round(self.wall_seconds, 3),
        }


def rule_counts(findings: Iterable[Finding]) -> Counter[str]:
    return Counter(item.rule_id for item in findings)
