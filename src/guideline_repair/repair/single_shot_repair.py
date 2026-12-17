"""The comparison baseline: Patcas and Motogna's function-level, zero-shot repair [1].

Each function gets one prompt carrying its SonarQube issues. The reply replaces the function
with no retrieval, no retry and no verification, reproducing the paper's method.
"""

from __future__ import annotations

import ast
import textwrap
from collections import defaultdict
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path

from guideline_repair.analysis.python_symbols import SymbolLocator
from guideline_repair.domain import MODULE_SYMBOL, Finding, Language, LlmUsage
from guideline_repair.repair.patch_verifier import write_atomically
from guideline_repair.repair.prompts import build_single_shot_prompt, extract_code_block


@dataclass
class SingleShotFileOutcome:
    path: str
    functions_attempted: int = 0
    functions_replaced: int = 0
    unusable_responses: int = 0
    usage: LlmUsage = field(default_factory=LlmUsage)


def reindent(code: str, indent: str) -> str:
    """Fit a reply to the function's original indentation, as the paper's apply scripts do."""
    return textwrap.indent(textwrap.dedent(code).strip("\n"), indent)


def replace_function(lines: list[str], start_line: int, end_line: int, new_code: str) -> list[str]:
    original = lines[start_line - 1]
    indent = original[: len(original) - len(original.lstrip())]
    return [
        *lines[: start_line - 1],
        *reindent(new_code, indent).split("\n"),
        *lines[end_line:],
    ]


def repair_file_single_shot(
    path: Path,
    relative: str,
    findings: Sequence[Finding],
    complete: Callable[[str], str],
) -> SingleShotFileOutcome:
    """Repair the functions of one file, from the bottom up so line numbers stay valid."""
    outcome = SingleShotFileOutcome(relative)
    source = path.read_text(encoding="utf-8", errors="surrogateescape")
    try:
        locator = SymbolLocator(ast.parse(source))
    except (SyntaxError, ValueError):
        return outcome

    by_function: dict[str, list[Finding]] = defaultdict(list)
    for finding in findings:
        if finding.symbol != MODULE_SYMBOL:
            by_function[finding.symbol].append(finding)
    spans = {span.qualified_name: span for span in locator.spans}
    targets = sorted(
        (spans[name] for name in by_function if name in spans),
        key=lambda span: span.start_line,
        reverse=True,
    )
    # A nested function sits inside its parent's replacement, so only outermost ones are sent.
    outermost = [
        span
        for span in targets
        if not any(
            other is not span
            and other.start_line <= span.start_line
            and span.end_line <= other.end_line
            for other in targets
        )
    ]

    lines = source.split("\n")
    for span in outermost:
        function_source = "\n".join(lines[span.start_line - 1 : span.end_line])
        relevant = [
            replace(item, column=item.line - span.start_line)
            for name, items in by_function.items()
            if name == span.qualified_name or name.startswith(f"{span.qualified_name}.")
            for item in items
        ]
        outcome.functions_attempted += 1
        reply = complete(build_single_shot_prompt(function_source, relevant))
        code = extract_code_block(reply, Language.PYTHON)
        if code is None:
            outcome.unusable_responses += 1
            continue
        lines = replace_function(lines, span.start_line, span.end_line, code)
        outcome.functions_replaced += 1
    write_atomically(path, "\n".join(lines))
    return outcome
