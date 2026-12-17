"""The hybrid repair of one file.

1. The trained detector flags rules in each function.
2. The LLM reviews the whole file, attached, and reports further issues.
3. The static checker (ESLint or ruff) reports what it finds in the file.
4. All three lists go to the LLM with the file attached; it returns the corrected file.
5. The result must parse, keep the file's definitions, add no suppressions and not shrink
   drastically. Otherwise the LLM gets the reason and tries again, up to ``max_attempts``.
6. The static checker runs on the accepted rewrite. While it still reports issues, the LLM
   gets its own rewrite back with those issues, up to ``max_rounds`` rewrites in all. A round
   that does not reduce the count ends the loop, and the rewrite with the fewest is kept.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from hybrid_repair.analysis.static_checker import Checker
from hybrid_repair.detection.rule_detector import RuleDetectorBase
from hybrid_repair.domain import FileFixResult, Issue
from hybrid_repair.llm.gemini_file_client import FileAttachment, LlmClient
from hybrid_repair.repair.file_validation import rejection_reasons
from hybrid_repair.repair.issue_collection import llm_issues, model_issues, without_duplicates
from hybrid_repair.repair.prompts import FIX_SYSTEM, extract_code, fix_prompt, follow_up_prompt


@dataclass
class FileFixOutcome:
    result: FileFixResult
    fixed_source: str | None = None


def normalise_newlines(original: str, rewritten: str) -> str:
    rewritten = rewritten.replace("\r\n", "\n")
    if not rewritten.endswith("\n"):
        rewritten += "\n"
    return rewritten.replace("\n", "\r\n") if "\r\n" in original else rewritten


def same_code(first: str, second: str) -> bool:
    return first.replace("\r\n", "\n").strip() == second.replace("\r\n", "\n").strip()


def _rewrite(
    base: str,
    original: str,
    file_name: str,
    language: str,
    llm: LlmClient,
    prompt_for: Callable[[str], str],
    max_attempts: int,
    result: FileFixResult,
    round_number: int,
    allow_renames: bool = False,
) -> str | None:
    """One rewrite round of ``base``: a validated candidate, ``base`` itself if the LLM left
    it unchanged, or None if every attempt was rejected."""
    rejection = ""
    for attempt in range(1, max_attempts + 1):
        result.attempts += 1
        reply = llm.generate(
            prompt_for(rejection), FIX_SYSTEM, attachment=FileAttachment(file_name, base)
        )
        result.usage.add(reply.usage)
        rewritten = extract_code(reply.text) or ""
        candidate = normalise_newlines(original, rewritten) if rewritten.strip() else ""
        if candidate and same_code(candidate, base):
            return base
        reasons = rejection_reasons(original, candidate, language, allow_renames)
        if not reasons:
            return candidate
        rejection = "; ".join(reasons)
        result.rejections.append(f"round {round_number}, attempt {attempt}: {rejection}")
    return None


def fix_source(
    source: str,
    file_name: str,
    language: str,
    detector: RuleDetectorBase | None,
    llm: LlmClient,
    max_attempts: int = 2,
    advisory: bool = False,
    checker: Checker | None = None,
    max_rounds: int = 1,
    allow_renames: bool = False,
) -> FileFixOutcome:
    """Fix ``source``. With ``allow_renames`` a public name may change spelling convention;
    the caller must then update the other files that use it (see project_fixer)."""
    result = FileFixResult(path=file_name, language=language, status="no_issues")
    result.model_issues = model_issues(source, language, detector)
    reviewed, usage = llm_issues(source, file_name, language, llm)
    result.usage.add(usage)
    result.linter_issues = checker(source, file_name, language) if checker else []
    result.llm_issues = without_duplicates(result.model_issues, reviewed, result.linter_issues)

    if not (result.model_issues or result.llm_issues or result.linter_issues):
        return FileFixOutcome(result)
    if advisory:
        result.status = "advisory"
        return FileFixOutcome(result)

    best: str | None = None
    best_remaining: list[Issue] = []
    base, remaining = source, list(result.linter_issues)
    for round_number in range(1, max(1, max_rounds) + 1):
        if round_number == 1:

            def prompt_for(rejection: str) -> str:
                return fix_prompt(
                    language,
                    result.model_issues,
                    result.llm_issues,
                    rejection,
                    result.linter_issues,
                    allow_renames,
                )
        else:
            pending = list(remaining)

            def prompt_for(rejection: str, pending: list[Issue] = pending) -> str:
                return follow_up_prompt(language, pending, rejection, allow_renames)

        candidate = _rewrite(
            base,
            source,
            file_name,
            language,
            llm,
            prompt_for,
            max_attempts,
            result,
            round_number,
            allow_renames,
        )
        if candidate is None or candidate is base:
            if round_number == 1:
                result.status = "unchanged" if candidate is base else "rejected"
            break
        try:
            remaining = checker(candidate, file_name, language) if checker else []
        except RuntimeError as error:
            # Keep the validated rewrite; only the further rounds are lost.
            result.note = f"static checker failed on the rewrite: {str(error)[:300]}"
            remaining = []
            if best is None:
                best, best_remaining = candidate, []
            break
        result.rounds.append(len(remaining))
        if best is not None and len(remaining) >= len(best_remaining):
            break
        best, best_remaining = candidate, remaining
        if not remaining:
            break
        base = candidate

    if best is None:
        return FileFixOutcome(result)
    result.status = "fixed"
    result.remaining_issues = best_remaining
    return FileFixOutcome(result, best)
