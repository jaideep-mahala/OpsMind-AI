# app/api/v1/endpoints/chat.py
import json
import time
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from opsmind_ai.llm import LLMError, LLMUnavailable
from opsmind_ai.rag import RagAnswer
from opsmind_ai.retrieval import Evidence
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db
from app.core.ratelimit import limit_user
from app.db.session import SessionLocal
from app.models import RagQuery, User
from app.schemas.chat import ChatRequest, ChatResponse, FeedbackIn, HistoryItem, SourceOut
from app.services import rag

router = APIRouter(prefix="/chat", tags=["chat"])


def _types(body: ChatRequest) -> list[str] | None:
    return [t.value for t in body.doc_types] if body.doc_types else None


def _window(body: ChatRequest):
    return (body.time_from, body.time_to) if (body.time_from or body.time_to) else None


def _source(e: Evidence, cited: bool) -> SourceOut:
    return SourceOut(n=e.n, chunk_id=e.chunk_id, document_id=e.document_id, filename=e.filename,
                     doc_type=e.doc_type, heading=e.heading, page=e.page,
                     score=round(e.score, 4), snippet=e.matched_text[:300], cited=cited,
                     dense_score=e.dense_score, rerank_score=e.rerank_score,
                     modality=e.meta.get("modality") if e.meta else None)


def _response(query_id, a: RagAnswer) -> ChatResponse:
    return ChatResponse(
        query_id=query_id, answer=a.answer, abstained=a.abstained, abstain_reason=a.abstain_reason,
        sources=[_source(e, e.n in a.cited) for e in a.evidence], warnings=a.warnings,
        model=a.model, prompt_version=a.prompt_version,
        retrieval_ms=a.retrieval_ms, generation_ms=a.generation_ms,
    )


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


@router.post("", response_model=ChatResponse, dependencies=[Depends(limit_user("chat", 20))])
def chat(body: ChatRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    org_id = user.org_id
    pipeline = rag.build_pipeline(db, org_id)
    try:
        answer = pipeline.answer(body.question, org_id, _types(body), _window(body))
    except LLMUnavailable:
        raise HTTPException(503, "LLM server unavailable. Is Ollama running?")
    except LLMError as exc:
        raise HTTPException(502, f"LLM error: {exc}")
    row = rag.log_query(db, org_id, body.question, answer, user_id=user.id)
    return _response(row.id, answer)


@router.post("/stream", dependencies=[Depends(limit_user("chat", 20))])
def chat_stream(body: ChatRequest, user: User = Depends(get_current_user)):
    org_id, user_id = user.org_id, user.id          # plain values: the request session may close mid-stream

    def events():
        # Own session: a request-scoped dependency may close before the stream ends.
        with SessionLocal() as db:
            try:
                pipeline = rag.build_pipeline(db, org_id)
                prepared = pipeline.prepare(body.question, org_id, _types(body), _window(body))
                yield _sse("sources", {"sources": [_source(e, False).model_dump()
                                                   for e in prepared.evidence]})
                if prepared.early:
                    final = prepared.early
                else:
                    parts, start = [], time.perf_counter()
                    for piece in pipeline.llm.stream(prepared.messages,
                                                     temperature=pipeline.temperature,
                                                     max_tokens=pipeline.max_tokens):
                        parts.append(piece)
                        yield _sse("token", {"text": piece})
                    final = pipeline.finalize(
                        prepared, "".join(parts), model=pipeline.llm.model, prompt_tokens=None,
                        completion_tokens=None,
                        generation_ms=int((time.perf_counter() - start) * 1000))
                row = rag.log_query(db, org_id, body.question, final, user_id=user_id)
                yield _sse("done", _response(row.id, final).model_dump(mode="json"))
            except LLMError as exc:
                yield _sse("error", {"detail": str(exc)})

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.get("/history", response_model=list[HistoryItem])
def history(limit: int = Query(10, le=50), user: User = Depends(get_current_user),
            db: Session = Depends(get_db)):
    stmt = (select(RagQuery).where(RagQuery.org_id == user.org_id, RagQuery.user_id == user.id)
            .order_by(RagQuery.created_at.desc()).limit(limit))
    return list(db.scalars(stmt))


@router.post("/{query_id}/feedback", status_code=204)
def feedback(query_id: uuid.UUID, body: FeedbackIn, user: User = Depends(get_current_user),
             db: Session = Depends(get_db)):
    row = db.scalar(select(RagQuery).where(RagQuery.id == query_id, RagQuery.org_id == user.org_id,
                                           RagQuery.user_id == user.id))
    if row is None:
        raise HTTPException(404, "Query not found")
    row.feedback, row.feedback_note = body.rating, (body.note or None)
    db.commit()
