"""The repair metrics of Patcas and Motogna [1], with their definitions.

For each function that had SonarQube issues:

* resolved: it parses, and none of its original rule identifiers remain (OIRR).
* safe: it parses, and no rule identifier is present that was not there before (SSR).
* complete: it is both resolved and safe (SRSR).

Each rate is the share of all evaluated functions, so an unattempted or unparsable function
counts against the rate. One addition to [1]: a function that disappeared counts as neither
resolved nor complete, since deleting code must not score as fixing it.
"""

from __future__ import annotations

import ast
from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass
from pathlib import Path

from guideline_repair.analysis.python_symbols import SymbolLocator
from guideline_repair.domain import MODULE_SYMBOL

FunctionKey = tuple[str, str]
FunctionRules = dict[FunctionKey, set[str]]


@dataclass(frozen=True)
class SonarIssue:
    rule: str
    path: str
    line: int
    message: str
    severity: str


def parse_sonar_issues(raw_issues: Iterable[dict], project_key: str) -> list[SonarIssue]:
    """Convert API records, dropping issues that have no line (they belong to a whole file)."""
    issues = []
    prefix = f"{project_key}:"
    for item in raw_issues:
        component = item.get("component", "")
        if "line" not in item or not component.startswith(prefix):
            continue
        issues.append(
            SonarIssue(
                item["rule"],
                component[len(prefix) :],
                int(item["line"]),
                item.get("message", ""),
                item.get("severity", ""),
            )
        )
    return issues


def _locators(project_dir: Path, paths: Iterable[str]) -> dict[str, SymbolLocator | None]:
    locators: dict[str, SymbolLocator | None] = {}
    for path in set(paths):
        file_path = project_dir / path
        try:
            source = file_path.read_text(encoding="utf-8", errors="replace")
            locators[path] = SymbolLocator(ast.parse(source))
        except (OSError, SyntaxError, ValueError):
            locators[path] = None
    return locators


def rules_by_function(project_dir: Path, issues: Iterable[SonarIssue]) -> FunctionRules:
    """Group issues under their enclosing function, as the unit of analysis in [1]."""
    issue_list = list(issues)
    locators = _locators(project_dir, (item.path for item in issue_list))
    grouped: FunctionRules = defaultdict(set)
    for issue in issue_list:
        locator = locators[issue.path]
        symbol = locator.symbol_at(issue.line) if locator else MODULE_SYMBOL
        if symbol != MODULE_SYMBOL:
            grouped[(issue.path, symbol)].add(issue.rule)
    return dict(grouped)


@dataclass(frozen=True)
class FunctionVerdict:
    path: str
    symbol: str
    parses: bool
    exists: bool
    resolved: bool
    safe: bool
    complete: bool
    rules_before: tuple[str, ...]
    rules_after: tuple[str, ...]


def judge_functions(
    before: Mapping[FunctionKey, set[str]],
    after: Mapping[FunctionKey, set[str]],
    repaired_dir: Path,
) -> list[FunctionVerdict]:
    locators = _locators(repaired_dir, (path for path, _ in before))
    verdicts = []
    for key in sorted(before):
        path, symbol = key
        locator = locators[path]
        parses = locator is not None
        exists = parses and any(span.qualified_name == symbol for span in locator.spans)
        original = before[key]
        current = after.get(key, set())
        resolved = parses and exists and not (original & current)
        safe = parses and not (current - original)
        verdicts.append(
            FunctionVerdict(
                path,
                symbol,
                parses,
                exists,
                resolved,
                safe,
                resolved and safe,
                tuple(sorted(original)),
                tuple(sorted(current)),
            )
        )
    return verdicts


@dataclass(frozen=True)
class RepairRates:
    functions: int
    srsr: float
    oirr: float
    ssr: float
    unparsable_functions: int
    missing_functions: int

    def to_dict(self) -> dict:
        return asdict(self)


def compute_rates(verdicts: Iterable[FunctionVerdict]) -> RepairRates:
    items = list(verdicts)
    total = len(items)
    if not total:
        return RepairRates(0, 0.0, 0.0, 0.0, 0, 0)
    return RepairRates(
        total,
        100 * sum(item.complete for item in items) / total,
        100 * sum(item.resolved for item in items) / total,
        100 * sum(item.safe for item in items) / total,
        sum(not item.parses for item in items),
        sum(item.parses and not item.exists for item in items),
    )


def issue_reduction_percent(issues_before: int, issues_after: int) -> float:
    """Share of issues removed in the evaluated files, comparable in form to [1]'s 36.02%."""
    return 100 * (issues_before - issues_after) / issues_before if issues_before else 0.0
