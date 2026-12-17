"""Look up a rule's guideline text in v1's catalogue, for prompts and reports."""

from __future__ import annotations

from guideline_repair.knowledge.rule_retriever import default_retriever

MAX_GUIDELINE_CHARS = 700


def catalogue_key(rule_id: str) -> str:
    """The detector prefixes ESLint rules with ``eslint:``; the catalogue does not."""
    return rule_id.removeprefix("eslint:")


def rule_title(rule_id: str) -> str:
    entry = default_retriever().lookup(catalogue_key(rule_id))
    if entry is None:
        return rule_id
    # ESLint entries use the rule id as title, with the summary on the text's first line.
    if entry.title == catalogue_key(rule_id) and entry.text:
        return entry.text.splitlines()[0].strip()
    return entry.title


def rule_guidance(rule_id: str) -> str:
    entry = default_retriever().lookup(catalogue_key(rule_id))
    if entry is None:
        return ""
    text = " ".join(entry.text.split())
    if len(text) > MAX_GUIDELINE_CHARS:
        text = text[:MAX_GUIDELINE_CHARS].rsplit(" ", 1)[0] + " ..."
    return text
