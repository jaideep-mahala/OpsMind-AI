# .../parsers/markdown.py
import re

from .base import ParsedDocument, ParsedSection, decode

HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")


def parse_markdown(data: bytes) -> ParsedDocument:
    sections, stack, buf = [], [], []
    in_fence = False

    def flush():
        body = "\n".join(buf).strip()
        if body:
            heading = " > ".join(title for _, title in stack) or None
            sections.append(ParsedSection(text=body, heading=heading))
        buf.clear()

    for line in decode(data).splitlines():
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
        match = None if in_fence else HEADING.match(line)
        if match:
            flush()
            level, title = len(match.group(1)), match.group(2).strip()
            while stack and stack[-1][0] >= level:
                stack.pop()
            stack.append((level, title))
        else:
            buf.append(line)
    flush()
    return ParsedDocument(sections=sections, metadata={"section_count": len(sections)})