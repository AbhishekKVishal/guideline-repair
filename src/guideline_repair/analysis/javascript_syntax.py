"""Tree-sitter helpers for parsing JavaScript and locating its functions."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass

import tree_sitter_javascript
from tree_sitter import Language, Node, Parser

from guideline_repair.domain import MODULE_SYMBOL

_LANGUAGE = Language(tree_sitter_javascript.language())
FUNCTION_NODE_TYPES = {
    "function_declaration",
    "generator_function_declaration",
    "function_expression",
    "generator_function",
    "arrow_function",
    "method_definition",
}


def parse_javascript(source: str) -> Node:
    """Parse source and return the root node; check ``root.has_error`` for validity."""
    return Parser(_LANGUAGE).parse(source.encode("utf-8")).root_node


def has_syntax_error(source: str) -> bool:
    return parse_javascript(source).has_error


def walk(node: Node) -> Iterator[Node]:
    stack = [node]
    while stack:
        current = stack.pop()
        yield current
        stack.extend(reversed(current.children))


def node_text(node: Node) -> str:
    return node.text.decode("utf-8", errors="replace") if node.text else ""


def _function_name(node: Node) -> str:
    name_node = node.child_by_field_name("name")
    if name_node is not None:
        return node_text(name_node)
    parent = node.parent
    if parent is not None and parent.type == "variable_declarator":
        target = parent.child_by_field_name("name")
        if target is not None:
            return node_text(target)
    if parent is not None and parent.type == "pair":
        key = parent.child_by_field_name("key")
        if key is not None:
            return node_text(key)
    if parent is not None and parent.type == "assignment_expression":
        target = parent.child_by_field_name("left")
        if target is not None:
            return node_text(target)
    return f"<anonymous@{node.start_point[0] + 1}>"


@dataclass(frozen=True)
class JavaScriptFunction:
    name: str
    start_line: int
    end_line: int
    source: str


def extract_functions(source: str) -> list[JavaScriptFunction]:
    """Return all functions in a file, including nested ones."""
    functions = []
    for node in walk(parse_javascript(source)):
        if node.type in FUNCTION_NODE_TYPES:
            functions.append(
                JavaScriptFunction(
                    name=_function_name(node),
                    start_line=node.start_point[0] + 1,
                    end_line=node.end_point[0] + 1,
                    source=node_text(node),
                )
            )
    return functions


def locate_javascript_symbol(source: str, line: int) -> str:
    """Name of the innermost function containing ``line``."""
    best: JavaScriptFunction | None = None
    for function in extract_functions(source):
        if function.start_line <= line <= function.end_line and (
            best is None or function.start_line >= best.start_line
        ):
            best = function
    return best.name if best else MODULE_SYMBOL
