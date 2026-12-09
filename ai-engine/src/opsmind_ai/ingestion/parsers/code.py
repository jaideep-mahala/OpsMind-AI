# .../parsers/code.py
from .base import ParsedDocument, ParsedSection, decode

CODE_LANGUAGES = {
    ".py": "python", ".js": "javascript", ".ts": "typescript", ".go": "go",
    ".java": "java", ".yaml": "yaml", ".yml": "yaml", ".json": "json",
    ".tf": "terraform", ".sh": "bash", ".sql": "sql", ".toml": "toml",
}
CODE_FILENAMES = {"dockerfile": "dockerfile", "makefile": "makefile"}


def parse_code(data: bytes, language: str) -> ParsedDocument:
    text = decode(data).strip()
    sections = [ParsedSection(text=text)] if text else []
    return ParsedDocument(sections, {"language": language, "line_count": text.count("\n") + 1})