from __future__ import annotations

from collections.abc import Callable

import pytest

from hybrid_repair.domain import TokenUsage
from hybrid_repair.llm.gemini_file_client import FileAttachment, LlmReply


class ScriptedLlm:
    """Stands in for Gemini: answers reviews and fixes from scripted functions."""

    def __init__(
        self,
        review: Callable[[str], str] = lambda _source: '{"issues": []}',
        fix: Callable[[str, str], str] | None = None,
    ) -> None:
        self.review = review
        self.fix = fix or (lambda source, _prompt: f"```python\n{source}```")
        self.calls: list[dict] = []

    def generate(
        self,
        prompt: str,
        system: str,
        attachment: FileAttachment | None = None,
        json_output: bool = False,
    ) -> LlmReply:
        source = attachment.content if attachment else ""
        self.calls.append({"prompt": prompt, "json": json_output, "file": attachment})
        text = self.review(source) if json_output else self.fix(source, prompt)
        return LlmReply(text, TokenUsage(1, 100, 50, 0.0, 0))


@pytest.fixture
def scripted_llm() -> type[ScriptedLlm]:
    return ScriptedLlm
