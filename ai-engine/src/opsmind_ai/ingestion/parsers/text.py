# .../parsers/text.py
from .base import ParsedDocument, ParsedSection, decode


def parse_text(data: bytes) -> ParsedDocument:
    text = decode(data).strip()
    sections = [ParsedSection(text=text)] if text else []
    return ParsedDocument(sections, {"line_count": text.count("\n") + 1 if text else 0})