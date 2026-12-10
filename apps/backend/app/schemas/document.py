# app/schemas/document.py
import uuid
from datetime import datetime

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


class UploadResponse(BaseModel):
    document: DocumentOut
    duplicate: bool


class IngestRequest(BaseModel):
    document_id: uuid.UUID