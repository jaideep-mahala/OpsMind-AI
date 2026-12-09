# .../parsers/html.py
import re

from bs4 import BeautifulSoup

from .base import ParsedDocument, ParsedSection, decode


def parse_html(data: bytes) -> ParsedDocument:
    soup = BeautifulSoup(decode(data), "html.parser")
    for tag in soup(["script", "style", "nav", "footer", "noscript"]):
        tag.decompose()
    title = soup.title.string.strip() if soup.title and soup.title.string else None
    text = re.sub(r"\n{3,}", "\n\n", soup.get_text("\n")).strip()
    sections = [ParsedSection(text=text, heading=title)] if text else []
    return ParsedDocument(sections, {"title": title})