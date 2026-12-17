"""Split identifiers into natural-language subtokens and expand abbreviations."""

from __future__ import annotations

import keyword
import re
from collections.abc import Iterable

_CAMEL_BOUNDARY = re.compile(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")
_IDENTIFIER = re.compile(r"[A-Za-z_$][A-Za-z0-9_$]*")
_JAVASCRIPT_KEYWORDS = frozenset(
    "break case catch class const continue debugger default delete do else export extends "
    "finally for function if import in instanceof let new return super switch this throw try "
    "typeof var void while with yield async await null true false undefined".split()
)
_KEYWORDS = frozenset(keyword.kwlist) | _JAVASCRIPT_KEYWORDS

ABBREVIATIONS = {
    "arg": "argument",
    "args": "arguments",
    "arr": "array",
    "attr": "attribute",
    "attrs": "attributes",
    "btn": "button",
    "buf": "buffer",
    "cfg": "configuration",
    "cls": "class",
    "cmd": "command",
    "cnt": "count",
    "col": "column",
    "conf": "configuration",
    "config": "configuration",
    "conn": "connection",
    "ctx": "context",
    "cur": "current",
    "db": "database",
    "df": "dataframe",
    "dir": "directory",
    "doc": "document",
    "dst": "destination",
    "elem": "element",
    "env": "environment",
    "err": "error",
    "fn": "function",
    "func": "function",
    "hdr": "header",
    "idx": "index",
    "impl": "implementation",
    "init": "initialize",
    "kwargs": "keyword arguments",
    "len": "length",
    "lib": "library",
    "max": "maximum",
    "min": "minimum",
    "misc": "miscellaneous",
    "msg": "message",
    "num": "number",
    "obj": "object",
    "opt": "option",
    "opts": "options",
    "param": "parameter",
    "params": "parameters",
    "pkg": "package",
    "pos": "position",
    "prev": "previous",
    "proc": "process",
    "ptr": "pointer",
    "qty": "quantity",
    "req": "request",
    "res": "response",
    "resp": "response",
    "ret": "return",
    "seq": "sequence",
    "src": "source",
    "stmt": "statement",
    "str": "string",
    "temp": "temporary",
    "tmp": "temporary",
    "util": "utility",
    "val": "value",
    "var": "variable",
}


def split_identifier(identifier: str) -> list[str]:
    """``parseHTTPResponse_v2`` becomes ``["parse", "http", "response", "v2"]``."""
    parts: list[str] = []
    for chunk in re.split(r"[_$]+", identifier):
        if chunk:
            parts.extend(_CAMEL_BOUNDARY.split(chunk))
    return [part.lower() for part in parts if part]


def expand_abbreviations(tokens: Iterable[str]) -> list[str]:
    expanded: list[str] = []
    for token in tokens:
        expanded.extend(ABBREVIATIONS.get(token, token).split())
    return expanded


def identifiers_in(source: str) -> list[str]:
    """Non-keyword identifiers in source order; string contents are not filtered out."""
    return [item for item in _IDENTIFIER.findall(source) if item not in _KEYWORDS]


def identifier_document(identifiers: Iterable[str]) -> str:
    """One whitespace-joined document of subtokens, ready for TF-IDF."""
    tokens: list[str] = []
    for identifier in identifiers:
        tokens.extend(expand_abbreviations(split_identifier(identifier)))
    return " ".join(tokens)
