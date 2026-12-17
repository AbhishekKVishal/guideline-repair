"""The patch-verify loop as a custom ADK agent, capped at three attempts.

``RepairLoopAgent`` alternates an ``LlmAgent`` that drafts the file with the deterministic
verifier. Only the verifier can end the loop with success, and the model has no tools at
all, so it cannot write a file or override a verdict.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from google.adk.agents import BaseAgent, LlmAgent
from google.adk.agents.invocation_context import InvocationContext
from google.adk.agents.readonly_context import ReadonlyContext
from google.adk.events import Event, EventActions
from google.adk.models import BaseLlm
from google.adk.runners import InMemoryRunner
from google.genai import types
from pydantic import ConfigDict

from guideline_repair.domain import Finding, Language, VerificationResult
from guideline_repair.llm.usage_tracking import ModelCallTracker
from guideline_repair.repair.patch_verifier import PatchVerifier
from guideline_repair.repair.prompts import (
    GROUNDED_SYSTEM_INSTRUCTION,
    build_grounded_prompt,
    extract_code_block,
    feedback_for,
)

MAX_ATTEMPTS = 3
REPAIR_TEMPERATURE = 0.1

_RESPONSE_KEY = "candidate_response"
_FEEDBACK_KEY = "verifier_feedback"
# ADK warns unless this matches the name of the package directory holding the agents.
_APP_NAME = "agents"


@dataclass(frozen=True)
class RepairRequest:
    file_path: Path
    display_path: str
    language: Language
    source: str
    findings_before: tuple[Finding, ...]
    targeted: tuple[Finding, ...]
    guideline_text: str


@dataclass
class LoopOutcome:
    accepted_source: str | None = None
    verdicts: list[VerificationResult] = field(default_factory=list)

    @property
    def attempts(self) -> int:
        return len(self.verdicts)


class RepairLoopAgent(BaseAgent):
    """Draft with the model, judge deterministically, feed back failures, and stop at the cap."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    author: LlmAgent
    # Typed as Any so Pydantic stores these objects as given. It would copy a typed list
    # or dataclass during validation, and the caller would never see the recorded outcome.
    verifier: Any
    request: Any
    outcome: Any
    max_attempts: int = MAX_ATTEMPTS
    skip_verification: bool = False

    async def _run_async_impl(self, ctx: InvocationContext) -> AsyncGenerator[Event, None]:
        for _attempt in range(self.max_attempts):
            async for event in self.author.run_async(ctx):
                yield event

            response = ctx.session.state.get(_RESPONSE_KEY, "") or ""
            candidate = extract_code_block(response, self.request.language)
            verdict = await self._judge(candidate)
            self.outcome.verdicts.append(verdict)

            if verdict.accepted:
                self.outcome.accepted_source = candidate
                return
            yield Event(
                author=self.name,
                invocation_id=ctx.invocation_id,
                actions=EventActions(
                    state_delta={_FEEDBACK_KEY: feedback_for(verdict.stage, verdict.detail)}
                ),
            )

    async def _judge(self, candidate: str | None) -> VerificationResult:
        if candidate is None:
            return VerificationResult(False, "no_code_block", "")
        if self.skip_verification:
            return VerificationResult(True, "unverified", "")
        request = self.request
        return await asyncio.to_thread(
            self.verifier.verify,
            request.file_path,
            request.display_path,
            request.language,
            request.source,
            candidate,
            request.findings_before,
            request.targeted,
        )


def _build_instruction(request: RepairRequest):
    """Rebuild the prompt each attempt, adding the verifier's feedback when there is any."""

    def provider(context: ReadonlyContext) -> str:
        prompt = build_grounded_prompt(
            request.display_path,
            request.language,
            request.source,
            request.targeted,
            request.guideline_text,
            context.state.get(_FEEDBACK_KEY, ""),
        )
        return f"{GROUNDED_SYSTEM_INSTRUCTION}\n\n{prompt}"

    return provider


async def _run_agent(agent: BaseAgent) -> None:
    runner = InMemoryRunner(agent=agent, app_name=_APP_NAME)
    session = await runner.session_service.create_session(app_name=_APP_NAME, user_id="local")
    start = types.Content(role="user", parts=[types.Part(text="Repair the file.")])
    async for event in runner.run_async(user_id="local", session_id=session.id, new_message=start):
        if event.error_code:
            raise RuntimeError(f"Model error {event.error_code}: {event.error_message}")


def run_repair_loop(
    model: BaseLlm,
    request: RepairRequest,
    verifier: PatchVerifier,
    tracker: ModelCallTracker,
    max_attempts: int = MAX_ATTEMPTS,
    skip_verification: bool = False,
) -> LoopOutcome:
    outcome = LoopOutcome()
    author = LlmAgent(
        name="patch_author",
        model=model,
        instruction=_build_instruction(request),
        include_contents="none",
        output_key=_RESPONSE_KEY,
        generate_content_config=types.GenerateContentConfig(temperature=REPAIR_TEMPERATURE),
        before_model_callback=tracker.before_model,
        after_model_callback=tracker.after_model,
    )
    agent = RepairLoopAgent(
        name="repair_loop",
        sub_agents=[author],
        author=author,
        verifier=verifier,
        request=request,
        outcome=outcome,
        max_attempts=max_attempts,
        skip_verification=skip_verification,
    )
    asyncio.run(_run_agent(agent))
    return outcome


__all__ = ["LoopOutcome", "RepairRequest", "run_repair_loop"]
