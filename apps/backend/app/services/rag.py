# app/services/rag.py
import uuid

from opsmind_ai.rag import RagAnswer, RagPipeline
from opsmind_ai.retrieval import Retriever
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import DocumentChunk, RagQuery
from app.services import ai


def _parent_lookup(db: Session, org_id: str):
    def lookup(ids: list[str]) -> dict[str, str]:
        rows = db.execute(
            select(DocumentChunk.id, DocumentChunk.text).where(
                DocumentChunk.org_id == org_id,
                DocumentChunk.id.in_([uuid.UUID(i) for i in ids]),
            )
        ).all()
        return {str(row.id): row.text for row in rows}
    return lookup


def build_retriever(db: Session, org_id: str) -> Retriever:
    return Retriever(
        ai.get_embedder(), ai.get_vector_store(), _parent_lookup(db, org_id),
        sparse_encoder=ai.get_sparse_encoder(), reranker=ai.get_reranker(),
        mode=settings.retrieval_mode, rrf_k=settings.rrf_k,
        rerank_candidates=settings.rerank_candidates,
    )


def build_pipeline(db: Session, org_id: str) -> RagPipeline:
    return RagPipeline(
        build_retriever(db, org_id), ai.get_llm(),
        top_k=settings.rag_top_k, candidate_k=settings.rag_candidate_k,
        min_score=settings.rag_min_score, min_rerank_score=settings.rag_min_rerank_score,
        max_context_chars=settings.rag_max_context_chars,
    )


def log_query(db: Session, org_id: str, question: str, answer: RagAnswer,
              user_id: uuid.UUID | None = None) -> RagQuery:
    row = RagQuery(
        org_id=org_id, user_id=user_id, question=question, answer=answer.answer, abstained=answer.abstained,
        abstain_reason=answer.abstain_reason, model=answer.model,
        prompt_version=answer.prompt_version, embedding_model=ai.get_embedder().model_name,
        source_chunk_ids=[e.chunk_id for e in answer.evidence], cited_numbers=answer.cited,
        warnings=answer.warnings, retrieval_ms=answer.retrieval_ms,
        generation_ms=answer.generation_ms, prompt_tokens=answer.prompt_tokens,
        completion_tokens=answer.completion_tokens,
    )
    db.add(row)
    db.commit()
    return row