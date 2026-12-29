import io
import json

import pytest

from testpilot_ai.agent import model as module


def test_groq_sends_strict_schema(monkeypatch):
    sent = []

    def fake_urlopen(request, timeout):
        sent.append(request)
        reply = {"choices": [{"message": {"content": '{"action": "back"}'}}]}
        return io.BytesIO(json.dumps(reply).encode())

    monkeypatch.setenv("GROQ_API_KEY", "fake")
    monkeypatch.setattr(module.urllib.request, "urlopen", fake_urlopen)

    assert module.GroqModel().complete("sys", "user") == '{"action": "back"}'
    schema = json.loads(sent[0].data)["response_format"]["json_schema"]
    assert schema["strict"] is True
    assert set(schema["schema"]["required"]) == set(schema["schema"]["properties"])


def test_missing_key_is_reported(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    with pytest.raises(module.ModelError, match="GROQ_API_KEY"):
        module.GroqModel()
