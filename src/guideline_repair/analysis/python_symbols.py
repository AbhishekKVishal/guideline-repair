"""Map source lines to their enclosing Python function or class."""

from __future__ import annotations

import ast
from bisect import bisect_right
from dataclasses import dataclass

from guideline_repair.domain import MODULE_SYMBOL


@dataclass(frozen=True)
class FunctionSpan:
    """Qualified name and extent of a function definition in a file."""

    qualified_name: str
    start_line: int
    end_line: int
    node: ast.FunctionDef | ast.AsyncFunctionDef


def collect_function_spans(tree: ast.AST) -> list[FunctionSpan]:
    """Return every function in the tree, with qualified names such as ``A.run.<locals>.f``."""
    spans: list[FunctionSpan] = []

    def visit(node: ast.AST, prefix: str) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.FunctionDef | ast.AsyncFunctionDef):
                name = f"{prefix}{child.name}"
                start = min([child.lineno] + [item.lineno for item in child.decorator_list])
                spans.append(FunctionSpan(name, start, child.end_lineno or child.lineno, child))
                visit(child, f"{name}.<locals>.")
            elif isinstance(child, ast.ClassDef):
                visit(child, f"{prefix}{child.name}.")
            else:
                visit(child, prefix)

    visit(tree, "")
    return spans


class SymbolLocator:
    """Answer "which function contains line N?", preferring the innermost match."""

    def __init__(self, tree: ast.AST) -> None:
        self.spans = sorted(collect_function_spans(tree), key=lambda span: span.start_line)
        self._starts = [span.start_line for span in self.spans]

    @classmethod
    def from_source(cls, source: str) -> SymbolLocator:
        return cls(ast.parse(source))

    def span_at(self, line: int) -> FunctionSpan | None:
        index = bisect_right(self._starts, line) - 1
        while index >= 0:
            span = self.spans[index]
            if span.start_line <= line <= span.end_line:
                return span
            index -= 1
        return None

    def symbol_at(self, line: int) -> str:
        span = self.span_at(line)
        return span.qualified_name if span else MODULE_SYMBOL


def locate_symbol(source: str, line: int) -> str:
    """Convenience lookup that tolerates unparsable source."""
    try:
        return SymbolLocator.from_source(source).symbol_at(line)
    except (SyntaxError, ValueError):
        return MODULE_SYMBOL
