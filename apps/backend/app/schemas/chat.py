# app/schemas/chat.py
import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.models import DocType


class ChatRequest(BaseModel):
    question: str = Field(min_length=3, max_length=2000)
    doc_types: list[DocType] | None = None
    time_from: datetime | None = None
    time_to: datetime | None = None


class SourceOut(BaseModel):
    n: int
    chunk_id: str
    document_id: str
    filename: str
    doc_type: str
    heading: str | None
    page: int | None
    score: float
    snippet: str
    cited: bool          # did the answer actually cite this source?
    dense_score: float | None
    rerank_score: float | None
    modality: str | None = None


class ChatResponse(BaseModel):
    query_id: uuid.UUID
    answer: str
    abstained: bool
    abstain_reason: str | None
    sources: list[SourceOut]
    warnings: list[str]
    model: str | None
    prompt_version: str
    retrieval_ms: int
    generation_ms: int


class SearchRequest(BaseModel):
    query: str = Field(min_length=2, max_length=2000)
    top_k: int = Field(5, ge=1, le=20)
    doc_types: list[DocType] | None = None
    mode: Literal["dense", "sparse", "hybrid"] | None = None
    rerank: bool | None = None
    time_from: datetime | None = None
    time_to: datetime | None = None


class EvidenceOut(BaseModel):
    n: int
    chunk_id: str
    document_id: str
    filename: str
    doc_type: str
    heading: str | None
    page: int | None
    score: float
    matched_text: str
    context: str
    parent_id: str | None
    meta: dict
    dense_score: float | None
    sparse_score: float | None
    rerank_score: float | None

class HistoryItem(BaseModel):
    id: uuid.UUID
    question: str
    abstained: bool
    created_at: datetime
    feedback: int | None


class FeedbackIn(BaseModel):
    rating: Literal[1, -1]
    note: str | None = None
