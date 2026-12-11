from opsmind_ai.ingestion.parsers import ParsedDocument

from .base import Chunk

SEPARATORS = ["\n\n", "\n", ". ", "; ", ", ", " "]


def _split(text: str, size: int, seps: list[str]) -> list[str]:
    if len(text) <= size:
        return [text]
    if not seps:                                   # no separator left: hard cut
        return [text[i:i + size] for i in range(0, len(text), size)]
    sep, rest = seps[0], seps[1:]
    parts = text.split(sep)
    if len(parts) == 1:
        return _split(text, size, rest)
    out = []
    for i, part in enumerate(parts):
        piece = part + (sep if i < len(parts) - 1 else "")
        out.extend(_split(piece, size, rest) if len(piece) > size else [piece])
    return out


def _merge(pieces: list[str], size: int, overlap: int) -> list[str]:
    chunks, cur = [], ""
    for piece in pieces:
        if cur and len(cur) + len(piece) > size:
            chunks.append(cur.strip())
            tail = cur[-overlap:] if overlap else ""
            cur = tail + piece
        else:
            cur += piece
    if cur.strip():
        chunks.append(cur.strip())
    return [c for c in chunks if c]


def split_text(text: str, size: int = 1000, overlap: int = 100) -> list[str]:
    text = text.strip()
    return _merge(_split(text, size, SEPARATORS), size, overlap) if text else []


def recursive_chunks(doc: ParsedDocument, size: int = 1000, overlap: int = 100) -> list[Chunk]:
    chunks: list[Chunk] = []
    for sec in doc.sections:
        for piece in split_text(sec.text, size, overlap):
            chunks.append(Chunk(ref=f"c{len(chunks)}", text=piece,
                                heading=sec.heading, page=sec.page))
    return chunks