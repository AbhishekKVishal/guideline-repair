"""Advisory mode: answer a developer's question about one file without changing it.

Read-only is enforced by construction: the agent's only tools read the file and report
findings, and nothing it can call writes to disk.
"""

from __future__ import annotations

import asyncio
import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from google.adk.agents import LlmAgent
from google.adk.models import BaseLlm
from google.adk.runners import InMemoryRunner
from google.genai import types

from guideline_repair.analysis.composite import analyse_file
from guideline_repair.domain import Finding
from guideline_repair.knowledge.rule_retriever import GuidelineRetriever, default_retriever
from guideline_repair.llm.usage_tracking import ModelCallTracker

# ADK warns unless this matches the name of the package directory holding the agents.
_APP_NAME = "agents"
_CITATION = re.compile(r"\[rule:\s*([^\]\s]+)\s*\]")

ADVISORY_INSTRUCTION = """\
You help a developer understand coding-guideline problems in one file. You cannot change
files. First call get_findings. Base your answer only on what the tools return: for every
problem you mention, cite its identifier exactly as [rule:ID], use lookup_guideline to
explain why it matters, and refer to the line number. Do not report a problem that
get_findings did not return. If the file has no findings, say so."""


@dataclass(frozen=True)
class AdvisoryAnswer:
    answer: str
    cited_rules: frozenset[str]
    pipeline_rules: frozenset[str]

    @property
    def is_grounded(self) -> bool:
        """The proposal's grounding criterion: citations match the verdict exactly."""
        return self.cited_rules == self.pipeline_rules


def extract_citations(answer: str) -> frozenset[str]:
    return frozenset(_CITATION.findall(answer))


def build_read_only_tools(
    path: Path, findings: Sequence[Finding], retriever: GuidelineRetriever
) -> list:
    """Create the agent's complete tool set, closed over one file."""

    def get_findings() -> dict:
        """Return the guideline violations the static analysers found in this file."""
        return {"findings": [item.to_dict() for item in findings]}

    def read_file() -> dict:
        """Return the full text of the file under discussion."""
        return {"path": str(path), "content": path.read_text(encoding="utf-8", errors="replace")}

    def lookup_guideline(rule_id: str) -> dict:
        """Return the guideline text for one rule identifier.

        Args:
            rule_id: an identifier returned by get_findings, such as E501 or no-var.
        """
        entry = retriever.lookup(rule_id)
        return entry.to_dict() if entry else {"error": f"No guideline text for {rule_id}"}

    return [get_findings, read_file, lookup_guideline]


async def _ask(agent: LlmAgent, question: str) -> str:
    runner = InMemoryRunner(agent=agent, app_name=_APP_NAME)
    session = await runner.session_service.create_session(app_name=_APP_NAME, user_id="local")
    message = types.Content(role="user", parts=[types.Part(text=question)])
    answer: list[str] = []
    async for event in runner.run_async(
        user_id="local", session_id=session.id, new_message=message
    ):
        if event.error_code:
            raise RuntimeError(f"Model error {event.error_code}: {event.error_message}")
        if event.is_final_response() and event.content and event.content.parts:
            answer.extend(part.text for part in event.content.parts if part.text)
    return "".join(answer)


def answer_question(
    path: Path,
    question: str,
    model: BaseLlm,
    tracker: ModelCallTracker,
    retriever: GuidelineRetriever | None = None,
) -> AdvisoryAnswer:
    findings = analyse_file(path, path.name)
    agent = LlmAgent(
        name="advisory_assistant",
        model=model,
        instruction=ADVISORY_INSTRUCTION,
        tools=build_read_only_tools(path, findings, retriever or default_retriever()),
        generate_content_config=types.GenerateContentConfig(temperature=0.1),
        before_model_callback=tracker.before_model,
        after_model_callback=tracker.after_model,
    )
    answer = asyncio.run(_ask(agent, question))
    return AdvisoryAnswer(
        answer, extract_citations(answer), frozenset(item.rule_id for item in findings)
    )
