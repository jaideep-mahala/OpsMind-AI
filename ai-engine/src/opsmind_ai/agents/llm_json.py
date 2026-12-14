import json
import re

from opsmind_ai.llm import Message
from opsmind_ai.rag.citations import strip_thinking


def extract_json(text: str) -> dict | None:
    """First parseable JSON object in the text, tolerating code fences and surrounding prose."""
    text = re.sub(r"```(?:json)?", "", strip_thinking(text))
    start = text.find("{")
    while start != -1:
        depth, in_str, escaped = 0, False, False
        for i in range(start, len(text)):
            ch = text[i]
            if in_str:
                if escaped:
                    escaped = False
                elif ch == "\\":
                    escaped = True
                elif ch == '"':
                    in_str = False
            elif ch == '"':
                in_str = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    try:
                        data = json.loads(text[start: i + 1])
                        if isinstance(data, dict):
                            return data
                    except json.JSONDecodeError:
                        pass
                    break
        start = text.find("{", start + 1)
    return None


def ask_json(llm, messages: list[Message], *, max_tokens: int = 900, retries: int = 1) -> dict | None:
    """Ask for JSON in plain text; on a parse failure, show the model its own output and retry."""
    attempt_messages = list(messages)
    for _ in range(retries + 1):
        result = llm.chat(attempt_messages, temperature=0.1, max_tokens=max_tokens)
        data = extract_json(result.text)
        if data is not None:
            return data
        attempt_messages = list(messages) + [
            Message("assistant", result.text[:1500]),
            Message("user", "That was not valid JSON. Reply again with ONLY one valid JSON "
                            "object and no other text."),
        ]
    return None
