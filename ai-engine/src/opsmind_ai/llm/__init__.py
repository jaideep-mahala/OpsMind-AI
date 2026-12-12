# llm/__init__.py
from .base import LLMError, LLMProvider, LLMResult, LLMUnavailable, Message
from .ollama import OllamaProvider

__all__ = ["LLMError", "LLMProvider", "LLMResult", "LLMUnavailable", "Message", "OllamaProvider"]