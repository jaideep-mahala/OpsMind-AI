# ai-engine/src/opsmind_ai/llm/base.py
from dataclasses import dataclass
from typing import Iterator, Protocol


class LLMError(Exception):
    pass


class LLMUnavailable(LLMError):
    """The server can't be reached (is Ollama running?)."""


@dataclass
class Message:
    role: str          # "system" | "user" | "assistant"
    content: str


@dataclass
class LLMResult:
    text: str
    model: str
    prompt_tokens: int | None
    completion_tokens: int | None
    latency_ms: int


class LLMProvider(Protocol):
    model: str

    def chat(self, messages: list[Message], *, temperature: float = 0.2,
             max_tokens: int = 800) -> LLMResult: ...

    def stream(self, messages: list[Message], *, temperature: float = 0.2,
               max_tokens: int = 800) -> Iterator[str]: ...

    def health(self) -> None: ...