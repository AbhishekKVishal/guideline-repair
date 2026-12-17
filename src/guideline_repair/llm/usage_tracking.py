"""Response cache, request pacing and token accounting, attached as ADK model callbacks.

The cache makes experiments resumable: when a daily quota runs out, rerunning the same
experiment replays finished calls for free and continues where it stopped. Cached calls
keep their originally recorded token counts, so RQ4's cost figures are unaffected.
"""

from __future__ import annotations

import hashlib
import json
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

from google.adk.agents.callback_context import CallbackContext
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.genai import types

from guideline_repair.domain import LlmUsage
from guideline_repair.paths import INTERIM_DATA_DIR

DEFAULT_CACHE_DIR = INTERIM_DATA_DIR / "llm_cache"


class RequestPacer:
    """Space out live model calls to stay under a requests-per-minute limit."""

    def __init__(self, requests_per_minute: float) -> None:
        self.interval = 60.0 / requests_per_minute if requests_per_minute > 0 else 0.0
        self._next_slot = 0.0
        self._lock = threading.Lock()

    def wait(self) -> None:
        with self._lock:
            now = time.monotonic()
            start = max(now, self._next_slot)
            self._next_slot = start + self.interval
        if start > now:
            time.sleep(start - now)


def request_fingerprint(request: LlmRequest, namespace: str) -> str:
    """Stable hash of everything that determines the model's answer."""
    config = request.config
    payload = {
        "namespace": namespace,
        "model": request.model,
        "system": str(config.system_instruction) if config else "",
        "temperature": config.temperature if config else None,
        "contents": [
            content.model_dump(mode="json", exclude_none=True) for content in request.contents
        ],
        "tools": sorted((request.tools_dict or {}).keys()),
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()


@dataclass
class ModelCallTracker:
    """Provide before/after model callbacks; one instance covers one logical run."""

    namespace: str = "default"
    cache_dir: Path | None = DEFAULT_CACHE_DIR
    pacer: RequestPacer | None = None
    usage: LlmUsage = field(default_factory=LlmUsage)
    cache_hits: int = 0
    _started: dict[str, float] = field(default_factory=dict)
    _pending_key: dict[str, str] = field(default_factory=dict)

    def _cache_path(self, key: str) -> Path | None:
        return self.cache_dir / key[:2] / f"{key}.json" if self.cache_dir else None

    def before_model(
        self, callback_context: CallbackContext, llm_request: LlmRequest
    ) -> LlmResponse | None:
        key = request_fingerprint(llm_request, self.namespace)
        invocation = callback_context.invocation_id
        path = self._cache_path(key)
        if path and path.exists():
            record = json.loads(path.read_text(encoding="utf-8"))
            self._record(record["prompt_tokens"], record["completion_tokens"], record["seconds"])
            self.cache_hits += 1
            return LlmResponse(
                content=types.Content.model_validate(record["content"]),
                partial=False,
            )
        if self.pacer:
            self.pacer.wait()
        self._pending_key[invocation] = key
        self._started[invocation] = time.monotonic()
        return None

    def after_model(
        self, callback_context: CallbackContext, llm_response: LlmResponse
    ) -> LlmResponse | None:
        invocation = callback_context.invocation_id
        key = self._pending_key.pop(invocation, None)
        if key is None or llm_response.partial:
            return None
        seconds = time.monotonic() - self._started.pop(invocation, time.monotonic())
        metadata = llm_response.usage_metadata
        prompt_tokens = (metadata.prompt_token_count or 0) if metadata else 0
        completion_tokens = (metadata.candidates_token_count or 0) if metadata else 0
        self._record(prompt_tokens, completion_tokens, seconds)
        path = self._cache_path(key)
        if path and llm_response.content and not llm_response.error_code:
            path.parent.mkdir(parents=True, exist_ok=True)
            temporary = path.with_suffix(".tmp")
            temporary.write_text(
                json.dumps(
                    {
                        "content": llm_response.content.model_dump(mode="json", exclude_none=True),
                        "prompt_tokens": prompt_tokens,
                        "completion_tokens": completion_tokens,
                        "seconds": seconds,
                    }
                ),
                encoding="utf-8",
            )
            temporary.replace(path)
        return None

    def _record(self, prompt_tokens: int, completion_tokens: int, seconds: float) -> None:
        self.usage.add(LlmUsage(1, prompt_tokens, completion_tokens, seconds))
