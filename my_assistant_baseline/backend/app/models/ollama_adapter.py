from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any, Iterator, Optional


class OllamaAdapter:
    def __init__(
        self,
        base_url: str = "http://localhost:11434/api",
        timeout: int = 120,
        *,
        keep_alive: str | None = None,
        default_options: Optional[dict[str, Any]] = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.keep_alive = (keep_alive or "").strip() or None
        self.default_options = dict(default_options or {})

    def _merge_options(self, options: Optional[dict[str, Any]]) -> dict[str, Any] | None:
        merged = dict(self.default_options)
        if options:
            merged.update(options)
        return merged or None

    @staticmethod
    def _sanitize_content(text: str) -> str:
        return (text or "").replace("<think>", "").replace("</think>", "").strip()

    def chat(
        self,
        *,
        model: str,
        messages: list[dict[str, str]],
        options: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        payload = {
            "model": model,
            "messages": messages,
            "stream": False,
            "think": False,
        }
        merged_options = self._merge_options(options)
        if merged_options:
            payload["options"] = merged_options
        if self.keep_alive:
            payload["keep_alive"] = self.keep_alive

        req = urllib.request.Request(
            url=f"{self.base_url}/chat",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                data = resp.read().decode("utf-8")
                parsed = json.loads(data)
                message = parsed.get("message", {}) or {}
                message["content"] = self._sanitize_content(message.get("content", ""))
                parsed["message"] = message
                return parsed
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"Ollama HTTP error {e.code}: {body}") from e
        except urllib.error.URLError as e:
            raise RuntimeError(f"Failed to reach Ollama at {self.base_url}: {e}") from e

    def stream_chat(
        self,
        *,
        model: str,
        messages: list[dict[str, str]],
        options: Optional[dict[str, Any]] = None,
    ) -> Iterator[str]:
        payload = {
            "model": model,
            "messages": messages,
            "stream": True,
            "think": False,
        }
        merged_options = self._merge_options(options)
        if merged_options:
            payload["options"] = merged_options
        if self.keep_alive:
            payload["keep_alive"] = self.keep_alive

        req = urllib.request.Request(
            url=f"{self.base_url}/chat",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                saw_content = False
                saw_thinking_only = False
                for raw in resp:
                    line = raw.decode("utf-8", errors="replace").strip()
                    if not line:
                        continue
                    item = json.loads(line)
                    if item.get("error"):
                        raise RuntimeError(f"Ollama stream error: {item['error']}")
                    message = item.get("message", {}) or {}
                    chunk = self._sanitize_content(message.get("content", ""))
                    if chunk:
                        saw_content = True
                        yield chunk
                    elif message.get("thinking"):
                        saw_thinking_only = True
                    if item.get("done") is True:
                        break
                if saw_thinking_only and not saw_content:
                    raise RuntimeError("Ollama returned thinking output but empty content stream")
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"Ollama HTTP error {e.code}: {body}") from e
        except urllib.error.URLError as e:
            raise RuntimeError(f"Failed to reach Ollama at {self.base_url}: {e}") from e
