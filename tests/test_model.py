import io
import json

import pytest

from testpilot_ai.agent import model as module


def test_groq_sends_strict_schema(monkeypatch):
    sent = []

    def fake_urlopen(request, timeout):
        sent.append(request)
        reply = {
            "choices": [{"message": {"content": '{"action": "back"}'}}],
            "usage": {
                "prompt_tokens": 12,
                "completion_tokens": 4,
                "total_tokens": 16,
            },
        }
        return io.BytesIO(json.dumps(reply).encode())

    monkeypatch.setenv("GROQ_API_KEY", "fake")
    monkeypatch.setattr(module.urllib.request, "urlopen", fake_urlopen)

    groq = module.GroqModel()
    assert groq.complete("sys", "user") == '{"action": "back"}'
    assert groq.usage["total_tokens"] == 16
    schema = json.loads(sent[0].data)["response_format"]["json_schema"]
    assert schema["strict"] is True
    assert set(schema["schema"]["required"]) == set(schema["schema"]["properties"])


def test_gemini_uses_api_key_and_tracks_usage(monkeypatch):
    sent = []

    def fake_urlopen(request, timeout):
        sent.append(request)
        reply = {
            "candidates": [
                {"content": {"parts": [{"text": '{"action": "back"}'}]}}
            ],
            "usageMetadata": {
                "promptTokenCount": 12,
                "candidatesTokenCount": 4,
                "totalTokenCount": 16,
            },
        }
        return io.BytesIO(json.dumps(reply).encode())

    monkeypatch.setenv("GEMINI_API_KEY", "fake-gemini-key")
    monkeypatch.setattr(module.urllib.request, "urlopen", fake_urlopen)

    gemini = module.GeminiModel()
    assert gemini.complete("sys", "user") == '{"action": "back"}'
    assert sent[0].full_url.endswith(
        "/models/gemini-3.5-flash-lite:generateContent"
    )
    assert sent[0].get_header("X-goog-api-key") == "fake-gemini-key"
    body = json.loads(sent[0].data)
    assert body["generationConfig"]["responseMimeType"] == "application/json"
    assert gemini.usage == {
        "prompt_tokens": 12,
        "completion_tokens": 4,
        "total_tokens": 16,
    }


def test_missing_key_is_reported(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    with pytest.raises(module.ModelError, match="GROQ_API_KEY"):
        module.GroqModel()


def test_missing_gemini_key_is_reported(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(module.ModelError, match="GEMINI_API_KEY"):
        module.GeminiModel()
