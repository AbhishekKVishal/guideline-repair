"""Shared fixtures, including a scripted model that stands in for Gemini."""

from __future__ import annotations

import subprocess
from collections.abc import AsyncGenerator
from pathlib import Path

import pytest
from google.adk.models import BaseLlm, LlmRequest, LlmResponse
from google.genai import types


class ScriptedLlm(BaseLlm):
    """Replay canned responses and record every request it receives."""

    responses: list[str] = []
    requests: list[LlmRequest] = []
    tool_calls: list[types.FunctionCall] = []

    async def generate_content_async(
        self, llm_request: LlmRequest, stream: bool = False
    ) -> AsyncGenerator[LlmResponse, None]:
        self.requests.append(llm_request)
        if self.tool_calls:
            call = self.tool_calls.pop(0)
            yield LlmResponse(
                content=types.Content(role="model", parts=[types.Part(function_call=call)])
            )
            return
        text = self.responses.pop(0) if self.responses else "no more scripted responses"
        yield LlmResponse(
            content=types.Content(role="model", parts=[types.Part(text=text)]),
            usage_metadata=types.GenerateContentResponseUsageMetadata(
                prompt_token_count=100, candidates_token_count=20
            ),
        )


@pytest.fixture
def scripted_llm():
    def factory(*responses: str, tool_calls=None) -> ScriptedLlm:
        return ScriptedLlm(
            model="scripted",
            responses=list(responses),
            requests=[],
            tool_calls=list(tool_calls or []),
        )

    return factory


@pytest.fixture
def git_project(tmp_path: Path) -> Path:
    """A small git repository with one violating module and a passing test."""
    project = tmp_path / "project"
    project.mkdir()
    (project / "calculator.py").write_text(
        "import os\n\n\ndef add(first, second):\n    return first + second\n", encoding="utf-8"
    )
    (project / "test_calculator.py").write_text(
        "from calculator import add\n\n\ndef test_add():\n    assert add(1, 2) == 3\n",
        encoding="utf-8",
    )
    for command in (
        ["init", "-q", "-b", "main"],
        ["add", "."],
        ["-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-q", "-m", "init"],
    ):
        subprocess.run(["git", *command], cwd=project, check=True)
    return project
