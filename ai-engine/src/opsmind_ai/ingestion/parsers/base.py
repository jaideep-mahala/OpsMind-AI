# ai-engine/src/opsmind_ai/ingestion/parsers/base.py
from dataclasses import dataclass, field


class UnsupportedFileType(Exception):
    pass


@dataclass
class ParsedSection:
    text: str
    page: int | None = None        # PDFs
    heading: str | None = None     # Markdown: "Guide > Database > Pooling"


@dataclass
class ParsedDocument:
    sections: list[ParsedSection]
    metadata: dict = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict) -> "ParsedDocument":
        return cls(
            sections=[ParsedSection(**s) for s in data["sections"]],
            metadata=data.get("metadata", {}),
        )

    @property
    def full_text(self) -> str:
        return "\n\n".join(s.text for s in self.sections)


def decode(data: bytes) -> str:
    return data.decode("utf-8", errors="replace").replace("\x00", "")