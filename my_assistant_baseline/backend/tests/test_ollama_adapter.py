from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from backend.app.models.ollama_adapter import OllamaAdapter


class _FakeResponse:
    def __init__(self, payload_lines=None, payload_obj=None):
        self._payload_lines = payload_lines
        self._payload_obj = payload_obj

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def read(self):
        return json.dumps(self._payload_obj).encode("utf-8")

    def __iter__(self):
        for line in self._payload_lines or []:
            yield json.dumps(line).encode("utf-8") + b"\n"


def test_chat_sends_think_false(monkeypatch):
    captured = {}

    def fake_urlopen(req, timeout):
        captured["body"] = json.loads(req.data.decode("utf-8"))
        return _FakeResponse(payload_obj={"message": {"content": "ok"}})

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    adapter = OllamaAdapter(base_url="http://example/api")
    result = adapter.chat(model="qwen3:4b", messages=[{"role": "user", "content": "hi"}])
    assert result["message"]["content"] == "ok"
    assert captured["body"]["think"] is False


def test_stream_chat_sends_think_false_and_reads_content(monkeypatch):
    captured = {}

    def fake_urlopen(req, timeout):
        captured["body"] = json.loads(req.data.decode("utf-8"))
        return _FakeResponse(payload_lines=[
            {"message": {"content": "你"}},
            {"message": {"content": "好"}, "done": True},
        ])

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    adapter = OllamaAdapter(base_url="http://example/api")
    chunks = list(adapter.stream_chat(model="qwen3:4b", messages=[{"role": "user", "content": "hi"}]))
    assert chunks == ["你", "好"]
    assert captured["body"]["think"] is False


def test_stream_chat_raises_clear_error_when_only_thinking_is_returned(monkeypatch):
    def fake_urlopen(req, timeout):
        return _FakeResponse(payload_lines=[
            {"message": {"thinking": "internal reasoning"}, "done": True},
        ])

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    adapter = OllamaAdapter(base_url="http://example/api")
    with pytest.raises(RuntimeError, match="thinking output but empty content"):
        list(adapter.stream_chat(model="qwen3:4b", messages=[{"role": "user", "content": "hi"}]))
