from opsmind_ai.ingestion.parsers import ParsedDocument

from .base import Chunk


def fixed_chunks(doc: ParsedDocument, size: int = 1000, overlap: int = 150) -> list[Chunk]:
    chunks: list[Chunk] = []
    for sec in doc.sections:
        text, start = sec.text, 0
        while start < len(text):
            piece = text[start:start + size].strip()
            if piece:
                chunks.append(Chunk(ref=f"c{len(chunks)}", text=piece,
                                    heading=sec.heading, page=sec.page))
            if start + size >= len(text):
                break
            start += size - overlap
    return chunks
