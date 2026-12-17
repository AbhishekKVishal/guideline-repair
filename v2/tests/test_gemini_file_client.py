import base64
import json

import httpx
from guideline_repair.llm.gemini_model import build_gemini_client

from hybrid_repair.llm.gemini_file_client import FileAttachment, GeminiFileClient


def test_file_is_attached_sent_with_the_key_and_cached(tmp_path):
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {"content": {"role": "model", "parts": [{"text": "```python\nx = 2\n```"}]}}
                ],
                "usageMetadata": {
                    "promptTokenCount": 40,
                    "candidatesTokenCount": 6,
                    "totalTokenCount": 46,
                },
            },
        )

    client = build_gemini_client("test-key", sync_transport=httpx.MockTransport(handler))
    llm = GeminiFileClient("gemini-test", requests_per_minute=0, cache_dir=tmp_path, client=client)
    attachment = FileAttachment("pkg/a.py", "x = 1\n")

    reply = llm.generate("Fix it.", "You fix code.", attachment)
    assert reply.text.startswith("```python")
    assert (reply.usage.calls, reply.usage.prompt_tokens, reply.usage.output_tokens) == (1, 40, 6)

    request = requests[0]
    assert request.headers["x-goog-api-key"] == "test-key"
    assert "authorization" not in request.headers
    assert "gemini-test:generateContent" in str(request.url)
    body = json.loads(request.content)
    parts = body["contents"][0]["parts"]
    inline = parts[0]["inlineData"]
    # The SDK writes mime_type in snake case; the REST API accepts either spelling.
    assert inline.get("mimeType", inline.get("mime_type")) == "text/plain"
    assert base64.b64decode(inline["data"]).decode("utf-8") == "x = 1\n"
    assert "pkg/a.py" in parts[1]["text"] and "Fix it." in parts[1]["text"]
    assert body["systemInstruction"]["parts"][0]["text"] == "You fix code."

    again = llm.generate("Fix it.", "You fix code.", attachment)
    assert len(requests) == 1
    assert again.text == reply.text and again.usage.cached_calls == 1
