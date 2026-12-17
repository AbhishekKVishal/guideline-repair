"""Call Gemini with a source file attached, authenticated with the Gemini API key.

The key is v1's (``GEMINI_API_KEY``, or the file ``hybrid-repair set-api-key`` writes).
Answers are cached on disk by a hash of everything that determines them, so rerunning a
fix after a quota stop replays finished calls instead of paying for them again.
"""

from __future__ import annotations

import hashlib
import json
import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from google import genai
from google.genai import types
from guideline_repair.llm.gemini_model import build_gemini_client
from guideline_repair.llm.usage_tracking import RequestPacer

from hybrid_repair.domain import TokenUsage
from hybrid_repair.paths import LLM_CACHE_DIR

ATTACHMENT_MIME_TYPE = "text/plain"


@dataclass(frozen=True)
class FileAttachment:
    name: str
    content: str


@dataclass
class LlmReply:
    text: str
    usage: TokenUsage


class LlmClient(Protocol):
    def generate(
        self,
        prompt: str,
        system: str,
        attachment: FileAttachment | None = None,
        json_output: bool = False,
    ) -> LlmReply: ...


def request_key(model: str, temperature: float, payload: dict) -> str:
    material = json.dumps({"model": model, "temperature": temperature, **payload}, sort_keys=True)
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


class GeminiFileClient:
    """Gemini over the API key, with file attachments, caching and pacing."""

    def __init__(
        self,
        model_name: str,
        temperature: float = 0.2,
        requests_per_minute: float = 8,
        cache_dir: Path | None = LLM_CACHE_DIR,
        client: genai.Client | None = None,
    ) -> None:
        self.model_name = os.environ.get("GUIDELINE_REPAIR_MODEL", model_name)
        self.temperature = temperature
        self.cache_dir = cache_dir
        self.pacer = RequestPacer(requests_per_minute)
        self.client = client or build_gemini_client()

    def _cache_path(self, key: str) -> Path | None:
        return self.cache_dir / key[:2] / f"{key}.json" if self.cache_dir else None

    def generate(
        self,
        prompt: str,
        system: str,
        attachment: FileAttachment | None = None,
        json_output: bool = False,
    ) -> LlmReply:
        payload = {
            "system": system,
            "prompt": prompt,
            "attachment": [attachment.name, attachment.content] if attachment else None,
            "json": json_output,
        }
        key = request_key(self.model_name, self.temperature, payload)
        path = self._cache_path(key)
        if path and path.exists():
            record = json.loads(path.read_text(encoding="utf-8"))
            return LlmReply(
                record["text"],
                TokenUsage(1, record["prompt_tokens"], record["output_tokens"], 0.0, 1),
            )

        parts = []
        if attachment is not None:
            parts.append(
                types.Part.from_bytes(
                    data=attachment.content.encode("utf-8"), mime_type=ATTACHMENT_MIME_TYPE
                )
            )
            prompt = f"The attached file is `{attachment.name}`.\n\n{prompt}"
        parts.append(types.Part(text=prompt))
        config = types.GenerateContentConfig(
            system_instruction=system,
            temperature=self.temperature,
            response_mime_type="application/json" if json_output else None,
        )
        self.pacer.wait()
        started = time.monotonic()
        response = self.client.models.generate_content(
            model=self.model_name,
            contents=[types.Content(role="user", parts=parts)],
            config=config,
        )
        seconds = time.monotonic() - started
        metadata = response.usage_metadata
        prompt_tokens = (metadata.prompt_token_count or 0) if metadata else 0
        output_tokens = (
            (metadata.candidates_token_count or 0) + (metadata.thoughts_token_count or 0)
            if metadata
            else 0
        )
        text = response.text or ""
        if path and text:
            path.parent.mkdir(parents=True, exist_ok=True)
            temporary = path.with_suffix(".tmp")
            temporary.write_text(
                json.dumps(
                    {"text": text, "prompt_tokens": prompt_tokens, "output_tokens": output_tokens}
                ),
                encoding="utf-8",
            )
            temporary.replace(path)
        return LlmReply(text, TokenUsage(1, prompt_tokens, output_tokens, seconds, 0))
