import ast
import re

from opsmind_ai.ingestion.parsers import ParsedDocument

from .base import Chunk
from .recursive import split_text

Block = tuple[str, dict]

_EVENT_START = re.compile(
    r"^\s*(\[?\d{4}-\d{2}-\d{2}|\d{2}:\d{2}:\d{2}|[A-Z][a-z]{2}\s+\d{1,2}\s\d{2}:\d{2}:\d{2}|\{)"
)
_TIMESTAMP = re.compile(r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}")


def _fit(blocks: list[Block], max_chars: int) -> list[Block]:
    out: list[Block] = []
    for text, meta in blocks:
        if not text.strip():
            continue
        if len(text) <= max_chars:
            out.append((text, meta))
        else:
            out.extend((piece, meta) for piece in split_text(text, max_chars, 0))
    return out


def chunk_python(text: str, max_chars: int) -> list[Block]:
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return [(p, {}) for p in split_text(text, max_chars, 0)]
    lines = text.splitlines()
    blocks: list[Block] = []
    cursor = 0
    for node in tree.body:
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        start = min([node.lineno] + [d.lineno for d in node.decorator_list]) - 1
        if start > cursor:
            blocks.append(("\n".join(lines[cursor:start]), {"symbol": "module-level code"}))
        kind = "class" if isinstance(node, ast.ClassDef) else "def"
        blocks.append(("\n".join(lines[start:node.end_lineno]), {"symbol": f"{kind} {node.name}"}))
        cursor = node.end_lineno
    if cursor < len(lines):
        blocks.append(("\n".join(lines[cursor:]), {"symbol": "module-level code"}))
    return _fit(blocks, max_chars)


def chunk_yaml(text: str, max_chars: int) -> list[Block]:
    blocks: list[Block] = []
    for document in re.split(r"(?m)^---\s*$", text):
        if not document.strip():
            continue
        kind = re.search(r"(?m)^kind:\s*(\S+)", document)
        name = re.search(r"(?m)^\s{2}name:\s*(\S+)", document)   # metadata.name (heuristic)
        meta = {"symbol": f"{kind.group(1)}/{name.group(1)}"} if kind and name else {}
        blocks.append((document.strip(), meta))
    return _fit(blocks, max_chars)


def chunk_dockerfile(text: str, max_chars: int) -> list[Block]:
    blocks: list[Block] = []
    for stage in re.split(r"(?im)^(?=FROM\s)", text):
        if not stage.strip():
            continue
        m = re.match(r"(?i)FROM\s+(\S+)(?:\s+AS\s+(\S+))?", stage.strip())
        symbol = f"stage {m.group(2) or m.group(1)}" if m else "preamble"
        blocks.append((stage.strip(), {"symbol": symbol}))
    return _fit(blocks, max_chars)


def chunk_log(text: str, max_chars: int) -> list[Block]:
    events, cur = [], []
    for line in text.splitlines():
        if cur and _EVENT_START.match(line):       # a new timestamped line starts a new event
            events.append("\n".join(cur))
            cur = []
        cur.append(line)                           # stack-trace lines attach to their event
    if cur:
        events.append("\n".join(cur))

    packed, buf, size = [], [], 0
    for event in events:
        parts = [event] if len(event) <= max_chars else split_text(event, max_chars, 0)
        for part in parts:
            if buf and size + len(part) + 1 > max_chars:
                packed.append("\n".join(buf))
                buf, size = [], 0
            buf.append(part)
            size += len(part) + 1
    if buf:
        packed.append("\n".join(buf))

    blocks: list[Block] = []
    for chunk in packed:
        stamps = _TIMESTAMP.findall(chunk)
        meta = {"ts_start": stamps[0].replace(" ", "T"),
                "ts_end": stamps[-1].replace(" ", "T")} if stamps else {}
        blocks.append((chunk, meta))
    return blocks


def _blocks_for(text: str, source_kind: str, max_chars: int) -> list[Block]:
    if source_kind == "code:python":
        return chunk_python(text, max_chars)
    if source_kind == "code:yaml":
        return chunk_yaml(text, max_chars)
    if source_kind == "code:dockerfile":
        return chunk_dockerfile(text, max_chars)
    if source_kind == "log":
        return chunk_log(text, max_chars)
    return [(p, {}) for p in split_text(text, max_chars, 0)]   # other languages: recursive for now


def structure_aware_chunks(doc: ParsedDocument, *, source_kind: str = "prose",
                           max_chars: int = 1500) -> list[Chunk]:
    chunks: list[Chunk] = []
    for sec in doc.sections:
        for text, meta in _blocks_for(sec.text, source_kind, max_chars):
            chunks.append(Chunk(ref=f"c{len(chunks)}", text=text,
                                heading=meta.get("symbol") or sec.heading,
                                page=sec.page, meta=dict(meta)))
    return chunks