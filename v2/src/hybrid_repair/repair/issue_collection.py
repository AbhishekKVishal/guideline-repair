"""Collect a file's issues from the trained detector and from the LLM's review."""

from __future__ import annotations

import json
import re
from collections.abc import Sequence

from hybrid_repair.analysis.code_units import extract_units
from hybrid_repair.detection.rule_detector import RuleDetectorBase
from hybrid_repair.domain import LLM_SOURCE, MODEL_SOURCE, Issue, TokenUsage
from hybrid_repair.llm.gemini_file_client import FileAttachment, LlmClient
from hybrid_repair.repair.guidelines import rule_title
from hybrid_repair.repair.prompts import REVIEW_SYSTEM, review_prompt

_JSON_OBJECT = re.compile(r"\{.*\}", re.DOTALL)


def model_issues(source: str, language: str, detector: RuleDetectorBase | None) -> list[Issue]:
    """Rules the detector predicts for each function, reported once per function and rule."""
    if detector is None:
        return []
    issues = [
        Issue(
            rule_id=item.rule_id,
            message=rule_title(item.rule_id),
            source=MODEL_SOURCE,
            line=item.unit.start_line,
            end_line=item.unit.end_line,
            symbol=item.unit.name,
            confidence=round(item.probability, 3),
        )
        for item in detector.detect(extract_units(source, language), language)
    ]
    # An outer function's text contains its nested functions, so both get flagged for a rule
    # that only one breaks. Keep the innermost, which says where to look.
    kept: list[Issue] = []
    for issue in sorted(issues, key=lambda item: (item.end_line - item.line, item.line)):
        if not any(
            other.rule_id == issue.rule_id
            and issue.line <= other.line
            and other.end_line <= issue.end_line
            for other in kept
        ):
            kept.append(issue)
    return sorted(kept, key=lambda item: (item.line, item.rule_id))


def parse_review(response: str) -> list[Issue]:
    """Issues from the review's JSON. Malformed entries are dropped, not guessed at."""
    match = _JSON_OBJECT.search(response)
    if not match:
        return []
    try:
        payload = json.loads(match.group())
    except json.JSONDecodeError:
        return []
    issues: list[Issue] = []
    for item in payload.get("issues", []) if isinstance(payload, dict) else []:
        if not isinstance(item, dict) or not str(item.get("message", "")).strip():
            continue
        line = item.get("line")
        line = int(line) if isinstance(line, int | float) and line > 0 else None
        issues.append(
            Issue(
                rule_id=str(item.get("rule") or "review").strip(),
                message=str(item["message"]).strip(),
                source=LLM_SOURCE,
                line=line,
            )
        )
    return issues


def llm_issues(
    source: str, file_name: str, language: str, llm: LlmClient
) -> tuple[list[Issue], TokenUsage]:
    reply = llm.generate(
        review_prompt(language),
        REVIEW_SYSTEM,
        attachment=FileAttachment(file_name, source),
        json_output=True,
    )
    return parse_review(reply.text), reply.usage


_RULE_PREFIXES = re.compile(r"^(?:eslint:|ruff:|sonarjs[:/]|python:|javascript:)+")


def _rule_name(rule_id: str) -> str:
    return _RULE_PREFIXES.sub("", rule_id)


def without_duplicates(
    found_by_model: Sequence[Issue],
    found_by_llm: Sequence[Issue],
    found_by_linter: Sequence[Issue] = (),
) -> list[Issue]:
    """LLM issues not already reported: by the model (same rule inside a flagged function) or
    by the static checker (same rule on the same line)."""

    def covered(issue: Issue) -> bool:
        return any(
            other.rule_id == issue.rule_id
            and issue.line is not None
            and other.line <= issue.line <= other.end_line
            for other in found_by_model
        ) or any(
            other.line == issue.line and _rule_name(other.rule_id) == _rule_name(issue.rule_id)
            for other in found_by_linter
        )

    seen: set[tuple[str, int | None]] = set()
    unique = []
    for issue in found_by_llm:
        key = (issue.rule_id, issue.line)
        if key in seen or covered(issue):
            continue
        seen.add(key)
        unique.append(issue)
    return unique
