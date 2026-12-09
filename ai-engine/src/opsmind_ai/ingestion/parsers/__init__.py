# .../parsers/__init__.py
from pathlib import Path

from .base import ParsedDocument, ParsedSection, UnsupportedFileType
from .code import CODE_FILENAMES, CODE_LANGUAGES, parse_code
from .html import parse_html
from .markdown import parse_markdown
from .pdf import parse_pdf
from .text import parse_text

__all__ = ["parse_file", "is_supported", "ParsedDocument", "ParsedSection", "UnsupportedFileType"]

_SIMPLE = {
    ".pdf": parse_pdf, ".md": parse_markdown, ".markdown": parse_markdown,
    ".html": parse_html, ".htm": parse_html, ".txt": parse_text, ".log": parse_text,
}


def is_supported(filename: str) -> bool:
    name = Path(filename).name.lower()
    ext = Path(name).suffix
    return ext in _SIMPLE or ext in CODE_LANGUAGES or name in CODE_FILENAMES


def parse_file(filename: str, data: bytes) -> ParsedDocument:
    name = Path(filename).name.lower()
    ext = Path(name).suffix
    if ext in _SIMPLE:
        return _SIMPLE[ext](data)
    if ext in CODE_LANGUAGES:
        return parse_code(data, CODE_LANGUAGES[ext])
    if name in CODE_FILENAMES:
        return parse_code(data, CODE_FILENAMES[name])
    raise UnsupportedFileType(filename)