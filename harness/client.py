"""OpenAI-compatible /v1/chat/completions client using Python stdlib only."""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any


@dataclass
class ChatResponse:
    content: str
    reasoning_content: str
    tool_calls: list[dict[str, Any]]
    finish_reason: str
    prompt_tokens: int
    completion_tokens: int
    elapsed_sec: float
    raw: dict[str, Any] = field(default_factory=dict)
    reasoning_tokens: int = 0

    @property
    def total_tokens(self) -> int:
        """Context consumed by this request (prompt + completion)."""
        return self.prompt_tokens + self.completion_tokens

    @property
    def tokens_per_sec(self) -> float:
        if self.elapsed_sec <= 0 or self.completion_tokens <= 0:
            return 0.0
        return self.completion_tokens / self.elapsed_sec


class OpenAIClient:
    """Minimal OpenAI-compatible chat completions client."""

    def __init__(
        self,
        base_url: str,
        model: str,
        api_key: str | None = None,
        timeout: float | None = None,
        temperature: float = 0.0,
        max_tokens: int | None = None,
        max_retries: int = 2,
        extra_body: dict[str, Any] | None = None,
    ):
        self.base_url = base_url.rstrip("/")
        if not self.base_url.endswith("/v1"):
            if "/v1/" not in self.base_url:
                self.base_url = self.base_url + "/v1"
        self.model = model
        self.api_key = api_key or os.environ.get("OPENAI_API_KEY") or "EMPTY"
        self.timeout = float(timeout) if (timeout is not None and float(timeout) > 0) else None
        self.temperature = temperature
        self.max_tokens = max_tokens if (max_tokens is not None and max_tokens > 0) else None
        self.max_retries = max_retries
        self.extra_body = extra_body or {}

    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        tool_choice: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> ChatResponse:
        url = f"{self.base_url}/chat/completions"
        eff_max_tokens = self.max_tokens if max_tokens is None else (max_tokens if max_tokens > 0 else None)
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": self.temperature if temperature is None else temperature,
        }
        if eff_max_tokens is not None:
            payload["max_tokens"] = eff_max_tokens
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = tool_choice or "auto"
        if self.extra_body:
            payload.update(self.extra_body)

        body = json.dumps(payload).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}",
        }

        last_err: Exception | None = None
        for attempt in range(self.max_retries + 1):
            req = urllib.request.Request(url, data=body, headers=headers, method="POST")
            t0 = time.monotonic()
            try:
                if self.timeout is not None:
                    resp_cm = urllib.request.urlopen(req, timeout=self.timeout)
                else:
                    resp_cm = urllib.request.urlopen(req)
                with resp_cm as resp:
                    raw_bytes = resp.read()
                elapsed = time.monotonic() - t0
                data = json.loads(raw_bytes.decode("utf-8"))
                choice = (data.get("choices") or [{}])[0]
                msg = choice.get("message") or {}
                usage = data.get("usage") or {}
                content = msg.get("content") or ""
                reasoning = msg.get("reasoning_content") or msg.get("reasoning") or ""
                tool_calls = msg.get("tool_calls") or []
                details = usage.get("completion_tokens_details") or {}
                return ChatResponse(
                    content=content,
                    reasoning_content=reasoning,
                    tool_calls=tool_calls,
                    finish_reason=choice.get("finish_reason") or "",
                    prompt_tokens=int(usage.get("prompt_tokens") or 0),
                    completion_tokens=int(usage.get("completion_tokens") or 0),
                    elapsed_sec=elapsed,
                    raw=data,
                    reasoning_tokens=int(details.get("reasoning_tokens") or 0),
                )
            except urllib.error.HTTPError as exc:
                err_body = ""
                try:
                    err_body = exc.read().decode("utf-8", errors="replace")[:500]
                except Exception:
                    pass
                last_err = RuntimeError(f"HTTP {exc.code} from {url}: {err_body}")
                if exc.code in (429, 500, 502, 503, 504) and attempt < self.max_retries:
                    time.sleep(2.0 * (attempt + 1))
                    continue
                raise last_err from exc
            except TimeoutError:
                # Don't retry deterministic requests that already exceeded the HTTP timeout.
                raise
            except Exception as exc:
                last_err = exc
                if attempt < self.max_retries:
                    time.sleep(2.0 * (attempt + 1))
                    continue
                raise

        assert last_err is not None
        raise last_err
