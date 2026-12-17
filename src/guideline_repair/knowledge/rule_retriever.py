"""Retrieve guideline text and worked examples for the findings in a file.

A rule identifier is an exact key, so lookup comes first. BM25 then adds the prose
guidance (mainly PEP 8 sections) that best matches the finding's message, because a
rule catalogue entry often says what is wrong without saying how to structure the fix.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass
from functools import lru_cache
from pathlib import Path

from rank_bm25 import BM25Okapi

from guideline_repair.domain import Finding

CATALOG_DIR = Path(__file__).parent / "catalog"
_TOKEN = re.compile(r"[a-z0-9]+")
MAX_RULE_TEXT_CHARS = 1800
MAX_PROSE_TEXT_CHARS = 900


@dataclass(frozen=True)
class GuidelineEntry:
    rule_id: str
    source: str
    title: str
    text: str
    example: str = ""

    def to_dict(self) -> dict[str, str]:
        return asdict(self)


def _tokenise(text: str) -> list[str]:
    return _TOKEN.findall(text.lower())


def load_catalog(catalog_dir: Path = CATALOG_DIR) -> list[GuidelineEntry]:
    entries: list[GuidelineEntry] = []
    for path in sorted(catalog_dir.glob("*.jsonl")):
        with path.open(encoding="utf-8") as handle:
            entries.extend(GuidelineEntry(**json.loads(line)) for line in handle if line.strip())
    return entries


def _truncate(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0] + " ..."


class GuidelineRetriever:
    """Exact rule lookup plus BM25 over prose guidance."""

    def __init__(self, entries: Sequence[GuidelineEntry]) -> None:
        self._by_rule = {entry.rule_id: entry for entry in entries}
        self._prose = [entry for entry in entries if entry.source == "PEP 8"]
        self._index = (
            BM25Okapi([_tokenise(f"{item.title} {item.text}") for item in self._prose])
            if self._prose
            else None
        )

    def lookup(self, rule_id: str) -> GuidelineEntry | None:
        return self._by_rule.get(rule_id)

    def search_prose(self, query: str, top_k: int = 1) -> list[GuidelineEntry]:
        tokens = _tokenise(query)
        if self._index is None or not tokens:
            return []
        scores = self._index.get_scores(tokens)
        ranked = sorted(range(len(scores)), key=lambda index: scores[index], reverse=True)
        return [self._prose[index] for index in ranked[:top_k] if scores[index] > 0]

    def for_findings(
        self, findings: Iterable[Finding], prose_per_file: int = 2
    ) -> list[GuidelineEntry]:
        """Distinct guideline entries for these findings, rule-specific entries first."""
        rule_ids: list[str] = []
        messages: list[str] = []
        for finding in findings:
            if finding.rule_id not in rule_ids:
                rule_ids.append(finding.rule_id)
                messages.append(finding.message)
        specific = [entry for rule in rule_ids if (entry := self.lookup(rule)) is not None]
        prose = self.search_prose(" ".join(messages), prose_per_file)
        return [*specific, *[item for item in prose if item not in specific]]


def format_guidelines(entries: Iterable[GuidelineEntry]) -> str:
    """Render retrieved entries for a prompt, with each rule identifier kept citable."""
    blocks: list[str] = []
    for entry in entries:
        limit = MAX_PROSE_TEXT_CHARS if entry.source == "PEP 8" else MAX_RULE_TEXT_CHARS
        block = [f"[{entry.rule_id}] ({entry.source}) {entry.title}", _truncate(entry.text, limit)]
        if entry.example:
            block.append(f"Worked example:\n{entry.example}")
        blocks.append("\n".join(block))
    return "\n\n".join(blocks)


@lru_cache(maxsize=1)
def default_retriever() -> GuidelineRetriever:
    return GuidelineRetriever(load_catalog())


__all__ = [
    "GuidelineEntry",
    "GuidelineRetriever",
    "default_retriever",
    "format_guidelines",
    "load_catalog",
]
