"""Exercise API-key authentication through the real SDK and real ADK, with only the network
replaced."""

import httpx
import pytest
from google.adk.models.google_llm import Gemini

from guideline_repair.llm import gemini_api_key
from guideline_repair.llm.gemini_api_key import (
    ApiKeyMissingError,
    forget_api_key,
    load_api_key,
    save_api_key,
)
from guideline_repair.llm.gemini_model import build_gemini_client, complete_prompt
from guideline_repair.llm.usage_tracking import ModelCallTracker

GEMINI_REPLY = {
    "candidates": [{"content": {"role": "model", "parts": [{"text": "hello"}]}}],
    "usageMetadata": {"promptTokenCount": 7, "candidatesTokenCount": 2},
}


@pytest.fixture
def key_file(tmp_path, monkeypatch):
    path = tmp_path / ".credentials" / "gemini_api_key.txt"
    monkeypatch.setattr(gemini_api_key, "API_KEY_FILE", path)
    monkeypatch.delenv(gemini_api_key.API_KEY_VARIABLE, raising=False)
    return path


def test_model_call_sends_the_api_key_in_the_header():
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=GEMINI_REPLY)

    client = build_gemini_client("test-key", async_transport=httpx.MockTransport(handler))
    tracker = ModelCallTracker(cache_dir=None)

    assert complete_prompt(Gemini(model="gemini-test", client=client), "Say hi", tracker) == "hello"

    request = seen[0]
    assert request.headers["x-goog-api-key"] == "test-key"
    assert "authorization" not in request.headers
    # The key travels in a header, never in the URL, so it stays out of logs.
    assert "test-key" not in str(request.url)
    assert request.url.host == "generativelanguage.googleapis.com"
    # ADK reports the API's usage counts, which is what RQ4 relies on.
    assert tracker.usage.prompt_tokens == 7
    assert tracker.usage.completion_tokens == 2


def test_environment_variable_wins_over_the_file(key_file, monkeypatch):
    save_api_key("from-file")
    assert load_api_key() == "from-file"
    monkeypatch.setenv(gemini_api_key.API_KEY_VARIABLE, " from-environment ")
    assert load_api_key() == "from-environment"


def test_missing_key_explains_where_to_put_it(key_file):
    with pytest.raises(ApiKeyMissingError, match="set-api-key"):
        load_api_key()


def test_saved_key_is_stripped_and_can_be_forgotten(key_file):
    assert save_api_key("  my-key\n") == key_file
    assert key_file.read_text(encoding="utf-8") == "my-key\n"
    assert forget_api_key() is True
    assert forget_api_key() is False
    with pytest.raises(ValueError):
        save_api_key("   ")
