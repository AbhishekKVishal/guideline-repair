"""Split a source file into the function-level units the rule detector scores."""

from __future__ import annotations

import ast
from dataclasses import dataclass
from pathlib import Path

from guideline_repair.analysis.javascript_syntax import extract_functions, has_syntax_error
from guideline_repair.analysis.python_symbols import collect_function_spans

PYTHON = "python"
JAVASCRIPT = "javascript"


@dataclass(frozen=True)
class CodeUnit:
    name: str
    start_line: int
    end_line: int
    source: str

    @property
    def line_count(self) -> int:
        return self.end_line - self.start_line + 1


def language_for(path: Path, languages: dict[str, str]) -> str | None:
    return languages.get(path.suffix.lower())


def is_valid_syntax(source: str, language: str) -> bool:
    if language == PYTHON:
        try:
            ast.parse(source)
        except (SyntaxError, ValueError):
            return False
        return True
    if language == JAVASCRIPT:
        return not has_syntax_error(source)
    raise ValueError(f"Unsupported language: {language}")


def extract_units(source: str, language: str, min_lines: int = 3) -> list[CodeUnit]:
    """Every function in the file, nested ones included, at least ``min_lines`` long."""
    if language == PYTHON:
        try:
            tree = ast.parse(source)
        except (SyntaxError, ValueError):
            return []
        lines = source.splitlines()
        units = [
            CodeUnit(
                span.qualified_name,
                span.start_line,
                span.end_line,
                "\n".join(lines[span.start_line - 1 : span.end_line]),
            )
            for span in collect_function_spans(tree)
        ]
    elif language == JAVASCRIPT:
        units = [
            CodeUnit(item.name, item.start_line, item.end_line, item.source)
            for item in extract_functions(source)
        ]
    else:
        raise ValueError(f"Unsupported language: {language}")
    return sorted(
        (unit for unit in units if unit.line_count >= min_lines),
        key=lambda unit: unit.start_line,
    )


def defined_names(source: str, language: str) -> set[str]:
    """Names of the file's functions, classes and methods: its interface to other files."""
    if language == PYTHON:
        tree = ast.parse(source)
        names: set[str] = set()
        for node in tree.body:
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                names.add(node.name)
            elif isinstance(node, ast.ClassDef):
                names.add(node.name)
                names.update(
                    f"{node.name}.{item.name}"
                    for item in node.body
                    if isinstance(item, ast.FunctionDef | ast.AsyncFunctionDef)
                )
        return names
    if language == JAVASCRIPT:
        functions = extract_functions(source)

        def is_nested(item) -> bool:
            return any(
                other is not item
                and other.start_line <= item.start_line
                and item.end_line <= other.end_line
                and (other.start_line, other.end_line) != (item.start_line, item.end_line)
                for other in functions
            )

        # Local helpers may be renamed freely; only outermost named functions are interface.
        return {
            item.name
            for item in functions
            if not item.name.startswith("<anonymous") and not is_nested(item)
        }
    raise ValueError(f"Unsupported language: {language}")
