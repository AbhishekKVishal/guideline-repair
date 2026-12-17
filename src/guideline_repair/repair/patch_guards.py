"""Reject patches that merely suppress a finding or delete functionality."""

from __future__ import annotations

import ast
import re
from collections import Counter

from guideline_repair.analysis.javascript_syntax import extract_functions
from guideline_repair.domain import Language

_SUPPRESSION_MARKERS = re.compile(
    r"(#\s*noqa\b|#\s*nosec\b|#\s*type:\s*ignore|#\s*pylint:\s*disable|#\s*pyright:\s*ignore"
    r"|#\s*ruff:\s*noqa|#\s*fmt:\s*off|NOSONAR|//\s*eslint-disable|/\*\s*eslint-disable"
    r"|@ts-ignore|@ts-nocheck)",
    re.IGNORECASE,
)
# A repair may tidy code, but shrinking a file this much is treated as deleting behaviour.
MINIMUM_RETAINED_CODE_FRACTION = 0.6


def added_suppressions(original: str, candidate: str) -> list[str]:
    """Suppression markers the patch added that the original did not already contain."""
    before = Counter(match.lower() for match in _SUPPRESSION_MARKERS.findall(original))
    after = Counter(match.lower() for match in _SUPPRESSION_MARKERS.findall(candidate))
    return sorted((after - before).elements())


def _python_public_api(source: str) -> set[str]:
    """Qualified names of public functions, classes and methods."""
    names: set[str] = set()

    def visit(node: ast.AST, prefix: str) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
                if not child.name.startswith("_") or child.name.startswith("__"):
                    names.add(f"{prefix}{child.name}")
                if isinstance(child, ast.ClassDef):
                    visit(child, f"{prefix}{child.name}.")
            elif isinstance(child, ast.If | ast.Try):
                visit(child, prefix)

    visit(ast.parse(source), "")
    return names


def _python_statement_count(source: str) -> int:
    """Statements excluding docstrings, so comment or doc edits do not count as deletion."""
    tree = ast.parse(source)
    count = 0
    for node in ast.walk(tree):
        if isinstance(node, ast.stmt):
            is_docstring = (
                isinstance(node, ast.Expr)
                and isinstance(node.value, ast.Constant)
                and isinstance(node.value.value, str)
            )
            count += not is_docstring
    return count


def _javascript_function_names(source: str) -> set[str]:
    return {
        function.name
        for function in extract_functions(source)
        if not function.name.startswith("<anonymous")
    }


def removed_functionality(original: str, candidate: str, language: Language) -> str | None:
    """Describe functionality the patch removed, or return None if none was removed."""
    if language is Language.PYTHON:
        missing = _python_public_api(original) - _python_public_api(candidate)
        if missing:
            return f"public definitions removed: {', '.join(sorted(missing))}"
        before, after = _python_statement_count(original), _python_statement_count(candidate)
        if before >= 10 and after < before * MINIMUM_RETAINED_CODE_FRACTION:
            return f"statement count fell from {before} to {after}"
        return None

    missing = _javascript_function_names(original) - _javascript_function_names(candidate)
    if missing:
        return f"named functions removed: {', '.join(sorted(missing))}"
    before = len(original.split())
    if before >= 50 and len(candidate.split()) < before * MINIMUM_RETAINED_CODE_FRACTION:
        return f"token count fell from {before} to {len(candidate.split())}"
    return None
