# app/services/ingestion.py
import json
import uuid
from datetime import datetime, timezone

from opsmind_ai.embeddings import Embedder, SparseEncoder
from opsmind_ai.ingestion.chunkers import chunk_document, embedding_text
from opsmind_ai.ingestion.parsers import ParsedDocument
from opsmind_ai.vectorstore import VectorStore
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import DocStatus, Document, DocumentChunk
from app.services.documents import get_document, parse_document
from app.services.storage import ObjectStore


def _source_kind(doc: Document) -> str:
    language = (doc.parse_info or {}).get("language")
    if language:
        return f"code:{language}"
    if doc.doc_type == "log" or doc.filename.lower().endswith(".log"):
        return "log"
    return "prose"


def run_ingestion(db: Session, store: ObjectStore, embedder: Embedder, sparse: SparseEncoder,
                  vstore: VectorStore, org_id: str, doc_id: uuid.UUID,
                  strategy: str = "auto") -> Document:
    doc = parse_document(db, store, org_id, doc_id)      # Stage 1 function; sets "failed" itself
    if doc.status == DocStatus.failed.value:
        return doc

    doc.status = DocStatus.indexing.value
    db.commit()
    try:
        parsed = ParsedDocument.from_dict(json.loads(store.get(doc.parsed_key)))
        result = chunk_document(
            parsed, document_id=str(doc.id), strategy=strategy,
            source_kind=_source_kind(doc), embed_fn=embedder.embed_documents,
        )
        embeddable = [c for c in result.chunks if not c.is_parent]   # parents are not embedded
        if not embeddable:
            raise ValueError("No indexable text found (scanned PDF? OCR arrives in Stage 7)")

        # 1. slow, side-effect-free: both embeddings of the same text
        texts = [embedding_text(c, doc.filename) for c in embeddable]
        vectors = embedder.embed_documents(texts)
        sparse_vectors = [sparse.encode_document(t) for t in texts]

        # 2. replace the previous index for this document (idempotent re-ingest)
        vstore.delete_document(org_id, doc.id)
        db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == doc.id))
        db.add_all(
            DocumentChunk(
                id=uuid.UUID(c.id), org_id=org_id, document_id=doc.id,
                parent_id=uuid.UUID(c.parent_id) if c.parent_id else None,
                strategy=result.strategy, chunk_index=c.index, is_parent=c.is_parent,
                heading=c.heading, page=c.page, text=c.text,
                char_count=len(c.text), meta=c.meta,
            )
            for c in result.chunks
        )
        db.flush()

        # 3. write vectors with a payload rich enough to filter and cite later
        points = []
        for chunk, vector, sparse_vec in zip(embeddable, vectors, sparse_vectors):
            payload = {
                **chunk.meta,
                "org_id": org_id, "document_id": str(doc.id), "chunk_id": chunk.id,
                "parent_id": chunk.parent_id, "doc_type": doc.doc_type,
                "filename": doc.filename, "doc_version": doc.version,
                "strategy": result.strategy, "chunk_index": chunk.index,
                "heading": chunk.heading, "page": chunk.page, "text": chunk.text,
                "embedding_model": embedder.model_name,
            }
            points.append((chunk.id, vector.tolist(), sparse_vec, payload))
        vstore.upsert(points)

        doc.status = DocStatus.indexed.value
        doc.chunk_strategy = result.strategy
        doc.chunk_count = len(embeddable)
        doc.embedding_model = embedder.model_name
        doc.indexed_at = datetime.now(timezone.utc)
        doc.error = None
        db.commit()
    except Exception as exc:
        db.rollback()
        doc.status = DocStatus.failed.value
        doc.error = f"{type(exc).__name__}: {exc}"[:500]
        db.commit()
    return doc


def list_chunks(db: Session, org_id: str, doc_id: uuid.UUID, limit: int, offset: int):
    get_document(db, org_id, doc_id)      # 404 + tenant check
    stmt = (
        select(DocumentChunk)
        .where(DocumentChunk.org_id == org_id, DocumentChunk.document_id == doc_id)
        .order_by(DocumentChunk.chunk_index).limit(limit).offset(offset)
    )
    return list(db.scalars(stmt))