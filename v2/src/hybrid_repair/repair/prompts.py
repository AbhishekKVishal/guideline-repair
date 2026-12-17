"""Prompts for the LLM steps: reviewing a file, rewriting it to fix every issue, further
rounds on what the static checker still finds, and updating callers of changed functions."""

from __future__ import annotations

import re
from collections.abc import Sequence

from hybrid_repair.analysis.code_units import JAVASCRIPT, PYTHON
from hybrid_repair.domain import Issue
from hybrid_repair.repair.guidelines import rule_guidance

GUIDELINE_FAMILIES = {
    PYTHON: "PEP 8 and SonarQube's Python rules (rule ids such as python:S1192)",
    JAVASCRIPT: "ESLint and SonarJS rules (rule ids such as eslint:no-var)",
}
FENCE_LANGUAGE = {PYTHON: "python", JAVASCRIPT: "javascript"}

REVIEW_SYSTEM = """\
You are a meticulous code reviewer. You check source files against published coding
guidelines and report only genuine violations, each with the line it is on. You never
report style preferences that the guidelines do not cover."""

FIX_SYSTEM = """\
You are a careful software engineer fixing coding-guideline violations. You change only
what the listed issues require, keep the program's behaviour exactly the same, and return
the whole corrected file."""

CALLER_SYSTEM = """\
You are a careful software engineer finishing a refactoring. You update only the calls you
are told about, so that each passes the same values as before, and return the whole file."""


def review_prompt(language: str) -> str:
    return (
        f"Review the attached {language} file against {GUIDELINE_FAMILIES[language]}.\n"
        "Look for: naming conventions, functions that are too complex or take too many "
        "parameters, duplicated string literals, unused variables, parameters or imports, "
        "commented-out code, TODO/FIXME notes, empty or overly broad exception handlers, "
        "redundant or collapsible conditions, and error-prone constructs.\n"
        "Also look for security problems: hard-coded passwords, keys and secrets; weak "
        "hashes (MD5, SHA-1) and constant salts; non-cryptographic random numbers used for "
        "tokens or keys; fixed or reused IVs and nonces, and weak cipher modes; eval, exec "
        "and similar dynamic code; shell commands built from strings; insecure temporary "
        "files and permissive file permissions; disabled certificate or hostname checks and "
        "old TLS versions; unsafe deserialisation; and SQL built from strings.\n\n"
        "Answer with JSON only, in this shape:\n"
        '{"issues": [{"line": 12, "rule": "python:S1192", "message": "one sentence"}]}\n'
        "Use the guideline's rule id when you know it, otherwise a short kebab-case name. "
        'If the file has no violations, answer {"issues": []}.'
    )


def _issue_line(number: int, issue: Issue) -> str:
    location = (
        f"in `{issue.symbol}` (lines {issue.line}-{issue.end_line})"
        if issue.symbol and issue.line
        else f"line {issue.line}"
        if issue.line
        else "location not given"
    )
    confidence = (
        f", model confidence {issue.confidence:.2f}" if issue.confidence is not None else ""
    )
    return f"{number}. [{issue.rule_id}] {location}{confidence}: {issue.message}"


def _issue_section(title: str, issues: Sequence[Issue], start: int) -> tuple[str, int]:
    lines = [title]
    number = start
    for issue in issues:
        number += 1
        lines.append(_issue_line(number, issue))
    return "\n".join(lines), number


def _guidance_section(issues: Sequence[Issue]) -> str:
    guidance = []
    for rule in dict.fromkeys(item.rule_id for item in issues):
        text = rule_guidance(rule)
        if text:
            guidance.append(f"[{rule}] {text}")
    return "What the rules require:\n" + "\n".join(guidance) if guidance else ""


def _names_requirement(renames: bool) -> str:
    if renames:
        return (
            "- Rename a module-level function, class, method or attribute only to follow the "
            "naming convention (for example fullName to full_name), and then update every use "
            "of it in this file; uses in other files are updated to match. Keep every other "
            "public name. Local variables, parameters and private helpers may be renamed.\n"
        )
    return (
        "- Keep the names of module-level functions, classes and methods, because other "
        "files use them. Local variables, parameters and private helpers may be renamed.\n"
    )


def _requirements(language: str, renames: bool = False) -> str:
    fence = FENCE_LANGUAGE[language]
    return (
        "Requirements:\n"
        "- Keep behaviour identical: same inputs give the same outputs and side effects. A "
        "security fix may change values that are not meant to be stable, such as hashes, "
        "tokens, signatures and ciphertexts, as long as the code that makes them and the code "
        "that checks them still agree (store a salt or IV with the value it was used for).\n"
        "- Fix a security issue completely, not just enough to change the pattern: use a "
        "fresh random IV or nonce for every encryption, stored with the ciphertext, never a "
        "fixed one (a repeated AES-GCM nonce is worse than the original problem); use a "
        "random salt per password; use the secrets module, crypto.randomBytes or "
        "crypto.randomInt for anything secret; read credentials and keys from the "
        "environment or configuration, without keeping the old literal as a fallback.\n"
        + _names_requirement(renames)
        + "- Change a public function's parameter list only when an issue requires it, such as "
        "too many parameters. Then make one clean change that callers can follow "
        "mechanically, such as grouping parameters into one options object. Every caller in "
        "other files is updated to the new form, so the old way of calling need not keep "
        "working: do not keep the old parameters through rest parameters, *args, **kwargs or "
        "checks on the arguments' types.\n"
        "- Do not silence issues with comments such as noqa, NOSONAR, eslint-disable, "
        "pylint: disable or type: ignore.\n"
        "- Do not delete functionality.\n"
        "- A model-flagged or review issue can be a false positive; if the code already "
        "complies, leave it. Static-checker issues come from an analyser run on this exact "
        "file, so fix every one of them.\n"
        "- Make no unrelated changes.\n"
        f"Return the complete corrected file in a single ```{fence} code block, and nothing else."
    )


def _rejection_section(rejection: str, start_from: str) -> str:
    return f"Your previous answer was rejected because: {rejection}. Start again from {start_from}."


def fix_prompt(
    language: str,
    model_issues: Sequence[Issue],
    llm_issues: Sequence[Issue],
    rejection: str = "",
    linter_issues: Sequence[Issue] = (),
    renames: bool = False,
) -> str:
    sections: list[str] = [
        f"Fix the guideline violations listed below in the attached {language} file."
    ]
    number = 0
    for title, issues in (
        ("Issues found by the trained guideline model:", model_issues),
        ("Issues found by code review:", llm_issues),
        ("Issues found by the static checker:", linter_issues),
    ):
        if issues:
            section, number = _issue_section(title, issues, number)
            sections.append(section)
    guidance = _guidance_section([*model_issues, *llm_issues, *linter_issues])
    if guidance:
        sections.append(guidance)
    sections.append(_requirements(language, renames))
    if rejection:
        sections.append(_rejection_section(rejection, "the attached original file"))
    return "\n\n".join(sections)


def follow_up_prompt(
    language: str, remaining: Sequence[Issue], rejection: str = "", renames: bool = False
) -> str:
    """A further round on the LLM's own rewrite, listing what the static checker still finds."""
    section, _ = _issue_section(
        "The attached file is your previous rewrite. The static checker still reports:",
        remaining,
        0,
    )
    sections = [section]
    guidance = _guidance_section(remaining)
    if guidance:
        sections.append(guidance)
    sections.append(
        "Fix these as well and keep every fix already made. If an issue cannot be fixed "
        "without changing behaviour, leave that one as it is."
    )
    sections.append(_requirements(language, renames))
    if rejection:
        sections.append(_rejection_section(rejection, "the attached file"))
    return "\n\n".join(sections)


def caller_update_prompt(
    language: str,
    defining_file: str,
    changes: Sequence[str],
    definitions: str,
    rejection: str = "",
) -> str:
    fence = FENCE_LANGUAGE[language]
    sections = [
        f"While fixing guideline violations in `{defining_file}`, these functions' parameters "
        "or names changed:\n" + "\n".join(f"- {item}" for item in changes),
        f"Their new definitions:\n```{fence}\n{definitions.rstrip()}\n```",
        "Update every call to these functions, and every use of a renamed name, in the "
        "attached file so that each passes the same values as before and so gets the same "
        "result. For a rename, use the new name.\n"
        "Requirements:\n"
        "- Change only those calls and uses. Keep every other line, every test, every "
        "assertion and "
        "every expected value exactly as it is.\n"
        "- If no call in the file needs to change, return the file unchanged.\n"
        f"Return the complete file in a single ```{fence} code block, and nothing else.",
    ]
    if rejection:
        sections.append(_rejection_section(rejection, "the attached file"))
    return "\n\n".join(sections)


_FENCED = re.compile(r"```[ \t]*([\w+-]*)[ \t]*\n(.*?)```", re.DOTALL)


def extract_code(response: str) -> str | None:
    """The longest fenced code block in the response, or None if there is none."""
    blocks = [body for _language, body in _FENCED.findall(response)]
    if not blocks:
        return None
    return max(blocks, key=len)
