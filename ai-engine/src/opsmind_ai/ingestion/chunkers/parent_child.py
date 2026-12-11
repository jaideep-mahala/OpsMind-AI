from opsmind_ai.ingestion.parsers import ParsedDocument

from .base import Chunk
from .recursive import split_text


def parent_child_chunks(doc: ParsedDocument, parent_size: int = 3000,
                        child_size: int = 500, child_overlap: int = 50) -> list[Chunk]:
    chunks: list[Chunk] = []
    n_parent = n_child = 0
    for sec in doc.sections:
        for parent_text in split_text(sec.text, parent_size, 0):
            parent_ref = f"p{n_parent}"
            n_parent += 1
            chunks.append(Chunk(ref=parent_ref, text=parent_text, heading=sec.heading,
                                page=sec.page, is_parent=True))
            for child_text in split_text(parent_text, child_size, child_overlap):
                chunks.append(Chunk(ref=f"c{n_child}", text=child_text, heading=sec.heading,
                                    page=sec.page, parent_ref=parent_ref))
                n_child += 1
    return chunks