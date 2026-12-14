import json
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Question:
    id: str
    question: str
    category: str
    answerable: bool = True
    relevant: list[list[dict]] = field(default_factory=list)   # groups of acceptable alternatives
    key_facts: list[str] = field(default_factory=list)
    reference_answer: str = ""


def load_golden(path: str | Path) -> list[Question]:
    return [Question(**item) for item in json.loads(Path(path).read_text())]
