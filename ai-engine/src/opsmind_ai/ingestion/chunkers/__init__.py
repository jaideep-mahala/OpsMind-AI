import uuid
from dataclasses import dataclass

from opsmind_ai.ingestion.parsers import ParsedDocument

from .base import Chunk, embedding_text
from .fixed import fixed_chunks
from .parent_child import parent_child_chunks
from .recursive import recursive_chunks
from .semantic import semantic_chunks
from .structure import structure_aware_chunks

__all__ = ["chunk_document", "embedding_text", "Chunk", "ChunkingResult", "STRATEGIES"]

STRATEGIES = ("auto", "fixed", "recursive", "semantic", "parent_child", "structure_aware")
_NAMESPACE = uuid.UUID("6f1c1c1e-5a0b-4f7e-9d0e-0b1d6a3b7c11")


@dataclass
class ChunkingResult:
    strategy: str            # the strategy actually used ("auto" is resolved)
    chunks: list[Chunk]


def resolve_strategy(strategy: str, source_kind: str) -> str:
    if strategy != "auto":
        return strategy
    return "parent_child" if source_kind == "prose" else "structure_aware"


def chunk_document(doc: ParsedDocument, *, document_id: str, strategy: str = "auto",
                   source_kind: str = "prose", embed_fn=None, **options) -> ChunkingResult:
    if strategy not in STRATEGIES:
        raise ValueError(f"Unknown chunking strategy: {strategy}")
    resolved = resolve_strategy(strategy, source_kind)

    if resolved == "fixed":
        chunks = fixed_chunks(doc, **options)
    elif resolved == "recursive":
        chunks = recursive_chunks(doc, **options)
    elif resolved == "semantic":
        if embed_fn is None:
            raise ValueError("semantic chunking needs embed_fn")
        chunks = semantic_chunks(doc, embed_fn, **options)
    elif resolved == "parent_child":
        chunks = parent_child_chunks(doc, **options)
    else:
        chunks = structure_aware_chunks(doc, source_kind=source_kind, **options)

    id_of = {}
    for i, chunk in enumerate(chunks):
        chunk.index = i
        chunk.id = str(uuid.uuid5(_NAMESPACE, f"{document_id}:{resolved}:{chunk.ref}"))
        id_of[chunk.ref] = chunk.id
    for chunk in chunks:
        if chunk.parent_ref:
            chunk.parent_id = id_of[chunk.parent_ref]
    return ChunkingResult(strategy=resolved, chunks=chunks)