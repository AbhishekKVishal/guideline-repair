"""Checks a rewritten file must pass before it may replace the original."""

from __future__ import annotations

import re
from collections.abc import Sequence
from difflib import SequenceMatcher

from hybrid_repair.analysis.code_units import defined_names, is_valid_syntax
from hybrid_repair.analysis.signatures import DEFINITION, convention_renames, signature_changes

SUPPRESSION = re.compile(
    r"noqa|NOSONAR|eslint-disable|pylint:\s*disable|type:\s*ignore|@ts-ignore|@ts-nocheck",
    re.IGNORECASE,
)
# A rewrite this much shorter than the original has probably dropped code.
MINIMUM_LENGTH_RATIO = 0.5


def _variadic(parameter: str) -> bool:
    """A JavaScript rest parameter or a Python *args / **kwargs (a bare * is not one)."""
    return parameter.startswith("...") or (parameter.startswith("*") and parameter != "*")


_IDENTIFIER = re.compile(r"[A-Za-z_$][\w$]*")


def _parameter_name(parameter: str) -> str:
    """``base`` for ``base``, ``base = 1``, ``base: int`` or ``...base``; a destructuring
    pattern is kept whole."""
    text = parameter.lstrip(".*").strip()
    match = _IDENTIFIER.match(text)
    return match.group(0) if match else text


def _code_lines(source: str) -> int:
    return sum(1 for line in source.splitlines() if line.strip())


def rejection_reasons(
    original: str, rewritten: str, language: str, allow_renames: bool = False
) -> list[str]:
    """Why ``rewritten`` may not replace ``original``; empty when it may. With
    ``allow_renames``, a public name may change spelling convention (fullName to full_name),
    because the other files that use it are then updated to match."""
    if not rewritten.strip():
        return ["the answer contained no code"]
    if not is_valid_syntax(rewritten, language):
        return ["the rewritten file has a syntax error"]
    reasons = []
    added = len(SUPPRESSION.findall(rewritten)) - len(SUPPRESSION.findall(original))
    if added > 0:
        reasons.append(f"it adds {added} suppression comment(s) instead of fixing the code")
    if is_valid_syntax(original, language):
        missing = defined_names(original, language) - defined_names(rewritten, language)
        if allow_renames:
            missing -= {
                rename.old
                for rename in convention_renames(original, rewritten, language)
                if rename.kind == DEFINITION
            }
        missing = sorted(missing)
        if missing:
            reasons.append(
                "it removes or renames definitions other files may use: " + ", ".join(missing)
            )
        for change in signature_changes(original, rewritten, language):
            shims = [
                parameter
                for parameter in change.new_parameters
                if _variadic(parameter) and parameter not in change.old_parameters
            ]
            # A new rest parameter is a shim only if it takes the place of named parameters
            # that were removed. Replacing `arguments` in a function that declared none is
            # the right fix and keeps every caller working.
            new_names = {_parameter_name(parameter) for parameter in change.new_parameters}
            absorbed = [
                parameter
                for parameter in change.old_parameters
                if not _variadic(parameter) and _parameter_name(parameter) not in new_names
            ]
            if shims and absorbed:
                reasons.append(
                    f"{change.name} keeps accepting its old parameters through "
                    f"{', '.join(shims)}; change the parameter list cleanly instead, since "
                    "the callers are updated to match"
                )
    if _code_lines(rewritten) < MINIMUM_LENGTH_RATIO * _code_lines(original):
        reasons.append(
            "it is less than half the length of the original, so code was probably deleted"
        )
    return reasons


_ASSERTION = re.compile(r"\bassert\w*\b|\bexpect\s*\(")


def caller_rejection_reasons(
    original: str, updated: str, language: str, function_names: Sequence[str]
) -> list[str]:
    """Why an updated caller may not replace ``original``. Only call sites of the changed
    functions may differ, and no test or assertion may disappear."""
    reasons = rejection_reasons(original, updated, language)
    if reasons:
        return reasons
    if len(_ASSERTION.findall(updated)) != len(_ASSERTION.findall(original)):
        reasons.append("it changes the number of assertions")
    mentions = re.compile(
        "|".join(rf"(?<![\w$]){re.escape(name)}(?![\w$])" for name in function_names)
    )
    old_lines, new_lines = original.splitlines(), updated.splitlines()
    for tag, i1, i2, j1, j2 in SequenceMatcher(None, old_lines, new_lines).get_opcodes():
        if tag == "equal":
            continue
        changed = [*old_lines[i1:i2], *new_lines[j1:j2]]
        if not any(mentions.search(line) for line in changed):
            reasons.append(
                f"it changes line {i1 + 1}, which calls none of: {', '.join(function_names)}"
            )
            break
    return reasons
