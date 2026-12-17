"""Prompt templates and model-output parsing for repair."""

from __future__ import annotations

import re
from collections.abc import Iterable

from guideline_repair.domain import Finding, Language

_CODE_BLOCK = re.compile(r"```[ \t]*([\w+-]*)[ \t]*\r?\n(.*?)```", re.DOTALL)

GROUNDED_SYSTEM_INSTRUCTION = """\
You repair coding-guideline violations in one source file.
Rules you must follow:
- Fix the listed findings by changing the code, following the quoted guideline text.
- Preserve behaviour and the public interface: keep every public function, class and
  method, and keep existing parameter names and defaults unless a finding requires it.
- Never silence a finding. Do not add noqa, nosec, pylint, type-ignore, NOSONAR or
  eslint-disable comments, and do not delete code to make a finding disappear.
- Change only what the findings require.
Return the complete corrected file in a single fenced code block and nothing else."""


def format_findings(findings: Iterable[Finding]) -> str:
    return "\n".join(
        f"- line {item.line}: [{item.rule_id}] {item.message} (in {item.symbol})"
        for item in findings
    )


def build_grounded_prompt(
    file_path: str,
    language: Language,
    source: str,
    findings: Iterable[Finding],
    guideline_text: str,
    feedback: str = "",
) -> str:
    """Whole-file rewrite prompt; ``guideline_text`` is empty when retrieval is ablated."""
    sections = [f"File: {file_path}", f"Findings to fix:\n{format_findings(findings)}"]
    if guideline_text:
        sections.append(f"Guidelines:\n{guideline_text}")
    if feedback:
        sections.append(
            "Your previous attempt was rejected by the verifier. Fix this problem while "
            f"still resolving the findings:\n{feedback}"
        )
    sections.append(f"Current file contents:\n```{language.value}\n{source}\n```")
    return "\n\n".join(sections)


def build_single_shot_prompt(function_source: str, findings: Iterable[Finding]) -> str:
    """The zero-shot, function-level prompt of Patcas and Motogna [1], word for word.

    Taken from ``gemini_fix_project_issues.py`` in the paper's replication package
    (doi:10.6084/m9.figshare.29605463). Do not edit: RQ3 compares against this text.
    """
    formatted_issues = "\n\n".join(
        f"{item.rule_id} - {item.message}\nCode: {_snippet(function_source, item)}"
        for item in findings
    )
    return f"""Please help fix the following code issues:

{formatted_issues}

Here's the code to fix:

{function_source}

Please provide a refactored version that addresses these issues. Focus on:
1. Maintaining the same functionality
2. Keeping the code readable and maintainable
3. Following Python best practices

Return only the fixed code without any explanations. Wrap the code in ```python...```."""


def _snippet(function_source: str, finding: Finding) -> str:
    """The code on the finding's starting line, as the replication package reports it."""
    lines = function_source.splitlines()
    offset = finding.column  # Function-relative line index, set by the baseline runner.
    if offset is not None and 0 <= offset < len(lines):
        return lines[offset].strip()
    return lines[0].strip() if lines else ""


def extract_code_block(response: str, language: Language | None = None) -> str | None:
    """Pull the code out of a model response, preferring a block tagged with the language."""
    blocks = _CODE_BLOCK.findall(response)
    if not blocks:
        return None
    wanted = {"python", "py"} if language is Language.PYTHON else {"javascript", "js", "jsx"}
    tagged = [body for tag, body in blocks if tag.lower() in wanted]
    return max(tagged or [body for _, body in blocks], key=len)


FEEDBACK_BY_STAGE = {
    "no_code_block": "Your response had no fenced code block with the corrected file.",
    "unchanged": "You returned the file unchanged, so no finding was fixed.",
    "parse": "The file did not parse: {detail}",
    "suppression": "You silenced a finding instead of fixing it: {detail}",
    "functionality_removed": "You deleted functionality: {detail}",
    "new_findings": "The change introduced new findings or fixed none:\n{detail}",
    "tests": "The project's tests now fail:\n{detail}",
}


def feedback_for(stage: str, detail: str) -> str:
    return FEEDBACK_BY_STAGE.get(stage, "{detail}").format(detail=detail)
