# app/schemas/document.py
import uuid
from datetime import datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    filename: str
    doc_type: str
    content_type: str
    size_bytes: int
    sha256: str
    version: int
    status: str
    error: str | None
    page_count: int | None
    char_count: int | None
    created_at: datetime
    chunk_strategy: str | None
    chunk_count: int | None
    embedding_model: str | None
    parse_info: dict


class UploadResponse(BaseModel):
    document: DocumentOut
    duplicate: bool


class IngestRequest(BaseModel):
    document_id: uuid.UUID
    strategy: Literal["auto", "fixed", "recursive", "semantic",
                      "parent_child", "structure_aware"] = "auto"

class ChunkOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    chunk_index: int
    parent_id: uuid.UUID | None
    is_parent: bool
    heading: str | None
    page: int | None
    char_count: int
    text: str
    meta: dict