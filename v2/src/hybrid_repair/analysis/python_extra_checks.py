"""Python checks the repair's static checker needs that neither ruff nor the rule checker in
``python_rule_checks`` has: SonarQube's nested conditional expressions (S3358), constant
password salts (S2053) and consecutive ``append`` calls (S9409, ruff's FURB113 is preview
only)."""

from __future__ import annotations

import ast
from collections.abc import Iterator

from hybrid_repair.analysis.python_rule_checks import Finding, parse_quietly

DESCRIPTIONS = {
    "python:S3358": "a conditional expression nested inside another; use an if statement",
    "python:S2053": "a password hash (pbkdf2_hmac, scrypt) with a constant salt; generate a "
    "random salt per password with os.urandom or secrets and store it with the hash",
    "python:S9409": "consecutive append() calls on the same list; use one extend() call",
}
# Where each key-derivation function takes its salt: (keyword, position).
_SALT_ARGUMENT = {"pbkdf2_hmac": ("salt", 2), "scrypt": ("salt", None)}


def _module_constants(tree: ast.Module) -> set[str]:
    """Module-level names assigned a str or bytes literal."""
    names = set()
    for statement in tree.body:
        if isinstance(statement, ast.Assign) and isinstance(statement.value, ast.Constant):
            if isinstance(statement.value.value, (str, bytes)):
                names.update(
                    target.id for target in statement.targets if isinstance(target, ast.Name)
                )
    return names


def _nested_conditionals(tree: ast.Module) -> Iterator[Finding]:
    inner: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.IfExp) and id(node) not in inner:
            nested = [
                child
                for part in (node.test, node.body, node.orelse)
                for child in ast.walk(part)
                if isinstance(child, ast.IfExp)
            ]
            if nested:
                inner.update(id(child) for child in nested)
                yield Finding(node.lineno, "python:S3358")


def _function_name(call: ast.Call) -> str:
    if isinstance(call.func, ast.Attribute):
        return call.func.attr
    return call.func.id if isinstance(call.func, ast.Name) else ""


def _constant_salts(tree: ast.Module) -> Iterator[Finding]:
    constants = _module_constants(tree)
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or _function_name(node) not in _SALT_ARGUMENT:
            continue
        keyword, position = _SALT_ARGUMENT[_function_name(node)]
        salt = next((item.value for item in node.keywords if item.arg == keyword), None)
        if salt is None and position is not None and len(node.args) > position:
            salt = node.args[position]
        literal = isinstance(salt, ast.Constant) and isinstance(salt.value, (str, bytes))
        if literal or (isinstance(salt, ast.Name) and salt.id in constants):
            yield Finding(node.lineno, "python:S2053")


def _append_target(statement: ast.stmt) -> str | None:
    if (
        isinstance(statement, ast.Expr)
        and isinstance(statement.value, ast.Call)
        and isinstance(statement.value.func, ast.Attribute)
        and statement.value.func.attr == "append"
        and len(statement.value.args) == 1
        and not statement.value.keywords
    ):
        return ast.unparse(statement.value.func.value)
    return None


def _consecutive_appends(tree: ast.Module) -> Iterator[Finding]:
    for node in ast.walk(tree):
        for field in ("body", "orelse", "finalbody"):
            block = getattr(node, field, None)
            if not isinstance(block, list):
                continue
            run_target, run_start, reported = None, 0, False
            for statement in block:
                target = _append_target(statement) if isinstance(statement, ast.stmt) else None
                if target is not None and target == run_target:
                    if not reported:  # one finding per run of appends, at its first line
                        yield Finding(run_start, "python:S9409")
                        reported = True
                else:
                    run_target, run_start, reported = target, statement.lineno, False


def check_source(source: str) -> list[Finding]:
    tree = parse_quietly(source)
    if tree is None:
        return []
    return sorted(
        {*_nested_conditionals(tree), *_constant_salts(tree), *_consecutive_appends(tree)}
    )
