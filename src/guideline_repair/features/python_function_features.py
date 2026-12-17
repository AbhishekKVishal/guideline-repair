"""AST-derived metrics and text channels for one Python function."""

from __future__ import annotations

import ast
import io
import textwrap
import tokenize
from dataclasses import asdict, dataclass

from guideline_repair.features.identifier_tokens import identifier_document

_BRANCHING = (ast.If, ast.For, ast.AsyncFor, ast.While, ast.Try, ast.With, ast.AsyncWith)
_FLOW_INCREMENTING = (ast.For, ast.AsyncFor, ast.While, ast.ExceptHandler, ast.IfExp)


@dataclass(frozen=True)
class FunctionMetrics:
    lines_of_code: int
    parameter_count: int
    max_nesting_depth: int
    cognitive_complexity: int
    comment_ratio: float
    return_count: int
    call_count: int
    has_docstring: int
    is_method: int
    is_private: int
    is_async: int

    def to_dict(self) -> dict[str, float]:
        return asdict(self)


def _max_nesting(node: ast.AST, depth: int = 0) -> int:
    deepest = depth
    for child in ast.iter_child_nodes(node):
        next_depth = depth + 1 if isinstance(child, _BRANCHING) else depth
        deepest = max(deepest, _max_nesting(child, next_depth))
    return deepest


def cognitive_complexity(function: ast.AST) -> int:
    """Cognitive complexity following Campbell's rules, as SonarQube's S3776 does.

    Each flow break costs 1 plus its nesting level, ``else``/``elif`` costs 1 flat,
    and each run of a boolean operator costs 1.
    """

    def children_score(node: ast.AST, nesting: int) -> int:
        return sum(score(child, nesting) for child in ast.iter_child_nodes(node))

    def score(node: ast.AST, nesting: int) -> int:
        if isinstance(node, ast.If):
            return (
                1
                + nesting
                + score(node.test, nesting)
                + sum(score(statement, nesting + 1) for statement in node.body)
                + score_orelse(node.orelse, nesting)
            )
        if isinstance(node, _FLOW_INCREMENTING):
            return 1 + nesting + children_score(node, nesting + 1)
        if isinstance(node, ast.BoolOp):
            return 1 + children_score(node, nesting)
        if isinstance(node, ast.Lambda | ast.FunctionDef | ast.AsyncFunctionDef):
            return children_score(node, nesting + 1)
        return children_score(node, nesting)

    def score_orelse(orelse: list[ast.stmt], nesting: int) -> int:
        if not orelse:
            return 0
        if len(orelse) == 1 and isinstance(orelse[0], ast.If):
            branch = orelse[0]
            return (
                1
                + score(branch.test, nesting)
                + sum(score(statement, nesting + 1) for statement in branch.body)
                + score_orelse(branch.orelse, nesting)
            )
        return 1 + sum(score(statement, nesting + 1) for statement in orelse)

    return children_score(function, 0)


def extract_comments(source: str) -> list[str]:
    """Comment text in a snippet; tokenisation errors yield whatever was read so far."""
    comments: list[str] = []
    try:
        for token in tokenize.generate_tokens(io.StringIO(source).readline):
            if token.type == tokenize.COMMENT:
                comments.append(token.string.lstrip("#").strip())
    except (tokenize.TokenError, IndentationError):
        pass
    return comments


def identifiers_of(node: ast.AST) -> list[str]:
    names: list[str] = []
    for child in ast.walk(node):
        if isinstance(child, ast.Name):
            names.append(child.id)
        elif isinstance(child, ast.Attribute):
            names.append(child.attr)
        elif isinstance(child, ast.arg):
            names.append(child.arg)
        elif isinstance(child, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            names.append(child.name)
        elif isinstance(child, ast.keyword) and child.arg:
            names.append(child.arg)
    return names


def compute_function_metrics(
    function: ast.FunctionDef | ast.AsyncFunctionDef, source: str, is_method: bool = False
) -> FunctionMetrics:
    arguments = function.args
    parameter_count = (
        len(arguments.posonlyargs)
        + len(arguments.args)
        + len(arguments.kwonlyargs)
        + bool(arguments.vararg)
        + bool(arguments.kwarg)
    )
    lines = [line for line in source.splitlines() if line.strip()]
    comments = extract_comments(textwrap.dedent(source))
    return FunctionMetrics(
        lines_of_code=len(lines),
        parameter_count=parameter_count,
        max_nesting_depth=_max_nesting(function),
        cognitive_complexity=cognitive_complexity(function),
        comment_ratio=round(len(comments) / max(len(lines), 1), 4),
        return_count=sum(isinstance(item, ast.Return) for item in ast.walk(function)),
        call_count=sum(isinstance(item, ast.Call) for item in ast.walk(function)),
        has_docstring=int(ast.get_docstring(function) is not None),
        is_method=int(is_method),
        is_private=int(function.name.startswith("_")),
        is_async=int(isinstance(function, ast.AsyncFunctionDef)),
    )


def text_channels(function: ast.AST, source: str) -> tuple[str, str]:
    """Return (identifier document, comment document) for TF-IDF."""
    comments = extract_comments(textwrap.dedent(source))
    docstring = ""
    if isinstance(function, ast.FunctionDef | ast.AsyncFunctionDef):
        docstring = ast.get_docstring(function) or ""
    return identifier_document(identifiers_of(function)), " ".join([docstring, *comments]).strip()


def features_for_source(source: str, is_method: bool = False) -> dict[str, float | str] | None:
    """Metrics and text channels for a standalone function snippet, or None if unparsable."""
    try:
        tree = ast.parse(textwrap.dedent(source))
    except (SyntaxError, ValueError):
        return None
    function = next(
        (node for node in tree.body if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)),
        None,
    )
    if function is None:
        return None
    identifiers, comments = text_channels(function, source)
    return {
        **compute_function_metrics(function, source, is_method).to_dict(),
        "identifier_text": identifiers,
        "comment_text": comments,
    }
