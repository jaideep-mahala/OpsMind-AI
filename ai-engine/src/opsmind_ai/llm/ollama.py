# ai-engine/src/opsmind_ai/llm/ollama.py
import json
import time
from dataclasses import asdict
from typing import Iterator

import httpx

from .base import LLMError, LLMResult, LLMUnavailable, Message


class OllamaProvider:
    def __init__(self, base_url: str = "http://localhost:11434", model: str = "qwen3.5:9b", *,
                 num_ctx: int = 8192, think: bool = False, keep_alive: str = "10m",
                 timeout: float = 180.0):
        self.model = model
        self.num_ctx = num_ctx        # set explicitly: the server default can be too small for RAG prompts
        self.think = think
        self.keep_alive = keep_alive
        self._client = httpx.Client(base_url=base_url, timeout=httpx.Timeout(timeout, connect=5.0))

    def _payload(self, messages: list[Message], temperature: float, max_tokens: int,
                 stream: bool) -> dict:
        return {
            "model": self.model,
            "messages": [asdict(m) for m in messages],
            "stream": stream,
            "think": self.think,
            "keep_alive": self.keep_alive,
            "options": {"temperature": temperature, "num_ctx": self.num_ctx,
                        "num_predict": max_tokens},
        }

    def chat(self, messages: list[Message], *, temperature: float = 0.2,
             max_tokens: int = 800) -> LLMResult:
        start = time.perf_counter()
        try:
            response = self._client.post(
                "/api/chat", json=self._payload(messages, temperature, max_tokens, False))
            response.raise_for_status()
        except httpx.ConnectError as exc:
            raise LLMUnavailable("Cannot reach Ollama. Is it running?") from exc
        except httpx.HTTPStatusError as exc:
            raise LLMError(f"Ollama returned {exc.response.status_code}: "
                           f"{exc.response.text[:200]}") from exc
        except httpx.HTTPError as exc:
            raise LLMError(f"Ollama request failed: {type(exc).__name__}") from exc
        data = response.json()
        return LLMResult(
            text=data.get("message", {}).get("content", ""),
            model=self.model,
            prompt_tokens=data.get("prompt_eval_count"),
            completion_tokens=data.get("eval_count"),
            latency_ms=int((time.perf_counter() - start) * 1000),
        )

    def stream(self, messages: list[Message], *, temperature: float = 0.2,
               max_tokens: int = 800) -> Iterator[str]:
        try:
            with self._client.stream(
                "POST", "/api/chat",
                json=self._payload(messages, temperature, max_tokens, True),
            ) as response:
                response.raise_for_status()
                for line in response.iter_lines():
                    if not line:
                        continue
                    data = json.loads(line)
                    if data.get("error"):
                        raise LLMError(data["error"])
                    piece = data.get("message", {}).get("content", "")
                    if piece:
                        yield piece
                    if data.get("done"):
                        break
        except httpx.ConnectError as exc:
            raise LLMUnavailable("Cannot reach Ollama. Is it running?") from exc
        except httpx.HTTPError as exc:
            raise LLMError(f"Ollama stream failed: {type(exc).__name__}") from exc

    def health(self) -> None:
        try:
            response = self._client.get("/api/tags")
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise LLMUnavailable("Cannot reach Ollama") from exc
        names = {m["name"] for m in response.json().get("models", [])}
        if self.model not in names:
            raise LLMError(f"Model '{self.model}' not found in Ollama. Available: {sorted(names)}")