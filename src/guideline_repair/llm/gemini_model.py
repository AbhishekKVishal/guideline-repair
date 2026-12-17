"""Build the ADK Gemini model from the Gemini API key, and run one-off prompts through ADK."""

from __future__ import annotations

import asyncio
import os
import uuid

import httpx
from google import genai
from google.adk.agents import LlmAgent
from google.adk.models import BaseLlm
from google.adk.models.google_llm import Gemini
from google.adk.runners import InMemoryRunner
from google.genai import types

from guideline_repair.llm.gemini_api_key import load_api_key
from guideline_repair.llm.usage_tracking import ModelCallTracker

DEFAULT_MODEL = os.environ.get("GUIDELINE_REPAIR_MODEL", "gemini-3.8-flash")
HTTP_TIMEOUT_SECONDS = 300.0
TRANSIENT_RETRY = types.HttpRetryOptions(
    attempts=6,
    initial_delay=5.0,
    max_delay=120.0,
    http_status_codes=[408, 429, 500, 502, 503, 504],
)
_APP_NAME = "agents"


def build_gemini_client(
    api_key: str | None = None,
    async_transport: httpx.AsyncBaseTransport | None = None,
    sync_transport: httpx.BaseTransport | None = None,
) -> genai.Client:
    """A Gemini API client authenticated with the API key (``load_api_key`` if none is given).

    The transports exist so tests can replace the network.
    """
    return genai.Client(
        vertexai=False,
        api_key=api_key or load_api_key(),
        http_options=types.HttpOptions(
            retry_options=TRANSIENT_RETRY,
            httpx_client=httpx.Client(timeout=HTTP_TIMEOUT_SECONDS, transport=sync_transport),
            httpx_async_client=httpx.AsyncClient(
                timeout=HTTP_TIMEOUT_SECONDS, transport=async_transport
            ),
        ),
    )


def build_gemini_model(model_name: str = DEFAULT_MODEL) -> Gemini:
    """Create an ADK model that calls Gemini with the API key."""
    return Gemini(model=model_name, client=build_gemini_client(), retry_options=TRANSIENT_RETRY)


def list_available_models() -> list[str]:
    """Models this API key can call for text generation."""
    client = build_gemini_client()
    return sorted(
        (model.name or "").removeprefix("models/")
        for model in client.models.list()
        if "generateContent" in (model.supported_actions or [])
    )


async def _run_agent_once(agent: LlmAgent, prompt: str) -> str:
    runner = InMemoryRunner(agent=agent, app_name=_APP_NAME)
    session = await runner.session_service.create_session(app_name=_APP_NAME, user_id="local")
    final_text: list[str] = []
    message = types.Content(role="user", parts=[types.Part(text=prompt)])
    async for event in runner.run_async(
        user_id="local", session_id=session.id, new_message=message
    ):
        if event.error_code:
            raise RuntimeError(f"Model error {event.error_code}: {event.error_message}")
        if event.is_final_response() and event.content and event.content.parts:
            final_text.extend(part.text for part in event.content.parts if part.text)
    return "".join(final_text)


def complete_prompt(
    model: BaseLlm,
    prompt: str,
    tracker: ModelCallTracker,
    system_instruction: str = "",
    temperature: float | None = None,
) -> str:
    """Send one prompt through an ADK agent, with caching and accounting applied."""
    configuration = (
        types.GenerateContentConfig(temperature=temperature) if temperature is not None else None
    )
    agent = LlmAgent(
        name=f"prompt_{uuid.uuid4().hex[:8]}",
        model=model,
        instruction=system_instruction,
        include_contents="default",
        generate_content_config=configuration,
        before_model_callback=tracker.before_model,
        after_model_callback=tracker.after_model,
    )
    return asyncio.run(_run_agent_once(agent, prompt))
