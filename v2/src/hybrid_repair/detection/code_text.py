"""Turn source code into text and numbers a classifier can use.

Many guideline rules are about surface form rather than meaning: a camelCase local in
Python, a string repeated four times, a TODO comment, commented-out code, a bare
``except``. A plain bag of words loses most of that, so identifiers also emit their naming
style, string literals and comments become marker tokens, and a few structural counts
(length, nesting, branching, parameters, repeated strings) are added as numeric features.
"""

from __future__ import annotations

import ast
import re
import textwrap
from collections import Counter

PYTHON = "python"
JAVASCRIPT = "javascript"

_PYTHON_LEXEMES = re.compile(
    r"""(?P<comment>\#[^\n]*)
    |(?P<string>[rRbBuUfF]{0,2}(?:\"\"\"[\s\S]*?\"\"\"|'''[\s\S]*?'''|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'))
    """,
    re.VERBOSE,
)
_JAVASCRIPT_LEXEMES = re.compile(
    r"""(?P<comment>//[^\n]*|/\*[\s\S]*?\*/)
    |(?P<string>"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|`(?:\\.|[^`\\])*`)
    """,
    re.VERBOSE,
)
_CODE_TOKEN = re.compile(
    r"[A-Za-z_$][A-Za-z0-9_$]*|\d+(?:\.\d+)?|===|!==|==|!=|<=|>=|=>|\*\*|//|&&|\|\||\?\?|\+=|-=|[^\sA-Za-z0-9_$]"
)
_SUBWORD = re.compile(r"[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[A-Z]+|\d+")
_CODE_IN_COMMENT = re.compile(
    r"(^\s*(return|if|for|while|def|class|import|from|var|let|const|function|print)\b)"
    r"|[=;{}]\s*$|\w+\(.*\)\s*;?\s*$|^\s*\w+\s*=[^=]"
)
_TODO = re.compile(r"\b(TODO|FIXME|XXX|HACK)\b", re.IGNORECASE)
_BRANCH_WORDS = {
    PYTHON: {"if", "elif", "for", "while", "except", "and", "or", "with", "case"},
    JAVASCRIPT: {"if", "for", "while", "catch", "case", "&&", "||", "?", "??"},
}


def identifier_style(name: str) -> str:
    core = name.strip("_$")
    if not core:
        return "underscore"
    if len(core) == 1:
        return "single"
    has_lower = any(char.islower() for char in core)
    has_upper = any(char.isupper() for char in core)
    if not has_lower and has_upper:
        return "upper_snake" if "_" in core else "upper"
    if has_lower and not has_upper:
        return "lower_snake" if "_" in core else "lower"
    if "_" in core:
        return "mixed_underscore"
    return "pascal" if core[0].isupper() else "camel"


def _lexemes(source: str, language: str) -> list[tuple[str, str]]:
    """Split into ("code" | "comment" | "string", text) segments in order."""
    pattern = _PYTHON_LEXEMES if language == PYTHON else _JAVASCRIPT_LEXEMES
    segments: list[tuple[str, str]] = []
    position = 0
    for match in pattern.finditer(source):
        if match.start() > position:
            segments.append(("code", source[position : match.start()]))
        segments.append((match.lastgroup or "code", match.group()))
        position = match.end()
    if position < len(source):
        segments.append(("code", source[position:]))
    return segments


def code_tokens(source: str, language: str) -> str:
    """Space-separated tokens for the vectoriser, including naming-style and marker tokens."""
    tokens = [f"lang_{language}"]
    for kind, text in _lexemes(source, language):
        if kind == "comment":
            body = text.lstrip("#/* ").rstrip("*/ ")
            tokens.append("tok_comment")
            if _TODO.search(body):
                tokens.append("tok_comment_todo")
            if _CODE_IN_COMMENT.search(body):
                tokens.append("tok_comment_code")
            tokens.extend(word.lower() for word in re.findall(r"[A-Za-z]{3,}", body)[:12])
        elif kind == "string":
            tokens.append("tok_string_fmt" if text[:1] in "fF`" else "tok_string")
            if len(text.strip("rRbBuUfF\"'`")) == 0:
                tokens.append("tok_string_empty")
        else:
            for token in _CODE_TOKEN.findall(text):
                if token[0].isalpha() or token[0] in "_$":
                    tokens.append(token.lower())
                    tokens.append(f"style_{identifier_style(token)}")
                    parts = _SUBWORD.findall(token)
                    if len(parts) > 1:
                        tokens.extend(part.lower() for part in parts)
                else:
                    tokens.append(token)
    return " ".join(tokens)


def _python_parameter_count(source: str) -> int | None:
    try:
        tree = ast.parse(textwrap.dedent(source))
    except (SyntaxError, ValueError):
        return None
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            arguments = node.args
            names = [*arguments.posonlyargs, *arguments.args, *arguments.kwonlyargs]
            names = [item for item in names if item.arg not in {"self", "cls"}]
            return len(names) + bool(arguments.vararg) + bool(arguments.kwarg)
    return None


def _javascript_parameter_count(source: str) -> int:
    match = re.search(r"\(([^)]*)\)", source)
    if not match or not match.group(1).strip():
        return 0
    return match.group(1).count(",") + 1


def structural_features(source: str, language: str) -> dict[str, float]:
    """Counts that rules about size, nesting, branching and repetition depend on."""
    lines = [line for line in source.splitlines() if line.strip()]
    segments = _lexemes(source, language)
    code = "".join(text for kind, text in segments if kind == "code")
    strings = [text for kind, text in segments if kind == "string" and len(text) > 4]
    comments = [text for kind, text in segments if kind == "comment"]
    tokens = _CODE_TOKEN.findall(code)

    if language == PYTHON:
        indents = [len(line) - len(line.lstrip(" ")) for line in lines]
        base = indents[0] if indents else 0
        depth = max(((indent - base) // 4 for indent in indents), default=0)
        parameters = _python_parameter_count(source)
    else:
        level = depth = 0
        for char in code:
            if char == "{":
                level += 1
                depth = max(depth, level)
            elif char == "}":
                level -= 1
        parameters = _javascript_parameter_count(source)

    string_counts = Counter(strings)
    branch_words = _BRANCH_WORDS[language]
    return {
        "lines": float(len(lines)),
        "max_depth": float(depth),
        "branches": float(sum(token in branch_words for token in tokens)),
        "parameters": float(parameters if parameters is not None else 0),
        "returns": float(tokens.count("return")),
        "max_string_repeat": float(max(string_counts.values(), default=0)),
        "strings_repeated_3": float(sum(count >= 3 for count in string_counts.values())),
        "comment_lines": float(len(comments)),
        "todo_comments": float(sum(bool(_TODO.search(item)) for item in comments)),
        "code_comments": float(
            sum(bool(_CODE_IN_COMMENT.search(item.lstrip("#/* "))) for item in comments)
        ),
        "bare_excepts": float(len(re.findall(r"except\s*:", code))),
        "empty_blocks": float(
            len(re.findall(r"^\s*pass\s*$", code, re.MULTILINE))
            if language == PYTHON
            else len(re.findall(r"\{\s*\}", code))
        ),
    }


STRUCTURAL_FEATURE_NAMES = list(structural_features("def f():\n    pass\n", PYTHON))
