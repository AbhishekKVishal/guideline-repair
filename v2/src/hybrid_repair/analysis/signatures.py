"""Function parameter lists, how a rewrite changed them, and which files call those functions.

Some guideline fixes change a file's interface: a parameter renamed to snake_case, eight
parameters folded into an options object, or a method or attribute renamed to follow the
naming convention. The fix of one file is then only complete once the other files that use
it are updated too.
"""

from __future__ import annotations

import ast
import re
from dataclasses import dataclass

from guideline_repair.analysis.javascript_syntax import (
    FUNCTION_NODE_TYPES,
    _function_name,
    node_text,
    parse_javascript,
    walk,
)

from hybrid_repair.analysis.code_units import JAVASCRIPT, PYTHON, defined_names


@dataclass(frozen=True)
class SignatureChange:
    name: str  # as ``defined_names`` reports it, e.g. "Catalog.search" or "shippingOption"
    old_parameters: tuple[str, ...]
    new_parameters: tuple[str, ...]

    @property
    def short_name(self) -> str:
        return self.name.rsplit(".", 1)[-1]

    @property
    def renames_only(self) -> bool:
        """Same number of parameters: positional callers keep working."""
        return len(self.old_parameters) == len(self.new_parameters)

    @property
    def renamed(self) -> dict[str, str]:
        if not self.renames_only:
            return {}
        return {
            old: new
            for old, new in zip(self.old_parameters, self.new_parameters, strict=True)
            if old != new
        }

    @property
    def definition_names(self) -> set[str]:
        return {self.name, self.short_name}

    def describe(self) -> str:
        return (
            f"{self.name}({', '.join(self.old_parameters)}) -> "
            f"{self.name}({', '.join(self.new_parameters)})"
        )

    def affects(self, source: str, language: str) -> bool:
        return calls_affected(source, language, self)


DEFINITION = "definition"
ATTRIBUTE = "attribute"


@dataclass(frozen=True)
class Rename:
    """A public function, class, method or (Python) instance attribute renamed to follow the
    naming convention, such as ``PatientRecord.fullName`` to ``PatientRecord.full_name``."""

    old: str
    new: str
    kind: str = DEFINITION

    @property
    def short_name(self) -> str:
        return self.old.rsplit(".", 1)[-1]

    @property
    def new_short_name(self) -> str:
        return self.new.rsplit(".", 1)[-1]

    @property
    def definition_names(self) -> set[str]:
        return {self.new, self.new_short_name}

    def describe(self) -> str:
        what = "the attribute " if self.kind == ATTRIBUTE else ""
        return f"{what}{self.old} renamed to {self.new}"

    def affects(self, source: str, language: str) -> bool:
        return references(source, language, self.short_name)


def _same_words(first: str, second: str) -> bool:
    """fullName, full_name and FullName are the same words in different conventions."""
    return first != second and first.replace("_", "").lower() == second.replace("_", "").lower()


def _pair_renames(removed: set[str], added: set[str], kind: str) -> list[Rename]:
    renames = []
    for old in sorted(removed):
        owner, _, short = old.rpartition(".")
        matches = [
            new
            for new in added
            if new.rpartition(".")[0] == owner and _same_words(short, new.rpartition(".")[2])
        ]
        if len(matches) == 1:
            renames.append(Rename(old, matches[0], kind))
    return renames


def _python_attributes(source: str) -> set[str]:
    """``Class.attribute`` for every ``self.attribute = ...`` in a class's methods."""
    attributes = set()
    for node in ast.parse(source).body:
        if not isinstance(node, ast.ClassDef):
            continue
        for item in ast.walk(node):
            targets = (
                item.targets
                if isinstance(item, ast.Assign)
                else [item.target]
                if isinstance(item, ast.AnnAssign | ast.AugAssign)
                else []
            )
            for target in targets:
                if (
                    isinstance(target, ast.Attribute)
                    and isinstance(target.value, ast.Name)
                    and target.value.id == "self"
                ):
                    attributes.add(f"{node.name}.{target.attr}")
    return attributes


def convention_renames(original: str, rewritten: str, language: str) -> list[Rename]:
    """Interface names the rewrite changed only in spelling convention."""
    before, after = defined_names(original, language), defined_names(rewritten, language)
    renames = _pair_renames(before - after, after - before, DEFINITION)
    if language == PYTHON:
        old, new = _python_attributes(original), _python_attributes(rewritten)
        renames += _pair_renames(old - new, new - old, ATTRIBUTE)
    return renames


def references(source: str, language: str, name: str) -> bool:
    """Whether ``source`` uses ``name`` as a name or attribute (not just in a string)."""
    if language == PYTHON:
        try:
            tree = ast.parse(source)
        except (SyntaxError, ValueError):
            return False
        return any(
            (isinstance(node, ast.Name) and node.id == name)
            or (isinstance(node, ast.Attribute) and node.attr == name)
            or (isinstance(node, ast.alias) and name in {node.name, node.asname})
            for node in ast.walk(tree)
        )
    if language == JAVASCRIPT:
        return re.search(rf"(?<![\w$'\"]){re.escape(name)}(?![\w$'\"])", source) is not None
    raise ValueError(f"Unsupported language: {language}")


def _python_parameters(node: ast.FunctionDef | ast.AsyncFunctionDef) -> tuple[str, ...]:
    arguments = node.args
    names = [item.arg for item in [*arguments.posonlyargs, *arguments.args]]
    if arguments.vararg:
        names.append(f"*{arguments.vararg.arg}")
    elif arguments.kwonlyargs:
        names.append("*")
    names += [item.arg for item in arguments.kwonlyargs]
    if arguments.kwarg:
        names.append(f"**{arguments.kwarg.arg}")
    return tuple(names)


def _python_signatures(source: str) -> dict[str, tuple[str, ...]]:
    signatures: dict[str, tuple[str, ...]] = {}
    for node in ast.parse(source).body:
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            signatures[node.name] = _python_parameters(node)
        elif isinstance(node, ast.ClassDef):
            for item in node.body:
                if isinstance(item, ast.FunctionDef | ast.AsyncFunctionDef):
                    signatures[f"{node.name}.{item.name}"] = _python_parameters(item)
    return signatures


def _javascript_parameters(node) -> tuple[str, ...]:
    parameters = node.child_by_field_name("parameters")
    if parameters is None:
        single = node.child_by_field_name("parameter")  # x => ...
        return (node_text(single),) if single is not None else ()
    return tuple(
        " ".join(node_text(child).split())
        for child in parameters.named_children
        if child.type != "comment"
    )


def _javascript_signatures(source: str) -> dict[str, tuple[str, ...]]:
    signatures: dict[str, tuple[str, ...]] = {}
    for node in walk(parse_javascript(source)):
        if node.type not in FUNCTION_NODE_TYPES:
            continue
        parent, nested = node.parent, False
        while parent is not None:
            if parent.type in FUNCTION_NODE_TYPES:
                nested = True
                break
            parent = parent.parent
        name = _function_name(node)
        if not nested and not name.startswith("<anonymous"):
            signatures.setdefault(name, _javascript_parameters(node))
    return signatures


def function_signatures(source: str, language: str) -> dict[str, tuple[str, ...]]:
    """Parameter lists of the file's interface functions (those ``defined_names`` reports)."""
    if language == PYTHON:
        return _python_signatures(source)
    if language == JAVASCRIPT:
        return _javascript_signatures(source)
    raise ValueError(f"Unsupported language: {language}")


def signature_changes(original: str, rewritten: str, language: str) -> list[SignatureChange]:
    before = function_signatures(original, language)
    after = function_signatures(rewritten, language)
    return [
        SignatureChange(name, before[name], after[name])
        for name in sorted(before.keys() & after.keys())
        if before[name] != after[name]
    ]


def _plain_identifier(text: str) -> bool:
    return re.fullmatch(r"[A-Za-z_$][\w$]*", text) is not None


def callers_need_update(change: SignatureChange, language: str) -> bool:
    """Whether any call site could break. Renaming a plain JavaScript parameter cannot."""
    if not change.renames_only:
        return True
    if language == JAVASCRIPT:
        return not all(
            _plain_identifier(old) and _plain_identifier(new) for old, new in change.renamed.items()
        )
    return bool(change.renamed)  # Python callers may pass the old name as a keyword


def _python_calls(source: str, short_name: str) -> list[ast.Call]:
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError):
        return []
    calls = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        function = node.func
        name = (
            function.id
            if isinstance(function, ast.Name)
            else function.attr
            if isinstance(function, ast.Attribute)
            else None
        )
        if name == short_name:
            calls.append(node)
    return calls


def calls_affected(source: str, language: str, change: SignatureChange) -> bool:
    """Whether ``source`` has a call the change could break."""
    if not callers_need_update(change, language):
        return False
    if language == PYTHON:
        calls = _python_calls(source, change.short_name)
        if not change.renames_only:
            return bool(calls)
        renamed = set(change.renamed)
        return any(keyword.arg in renamed for call in calls for keyword in call.keywords)
    if language == JAVASCRIPT:
        return re.search(rf"(?<![\w$]){re.escape(change.short_name)}\s*\(", source) is not None
    raise ValueError(f"Unsupported language: {language}")
