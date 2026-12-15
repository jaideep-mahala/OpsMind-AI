# app/api/v1/endpoints/knowledge.py
import json
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy.orm import Session
from kombu.exceptions import OperationalError

from app.api.deps import current_org_id, get_db, get_store, require_role
from app.models import DocStatus, User
from app.schemas.document import ChunkOut, DocumentOut, IngestRequest
from app.services import ai, audit, ingestion
from app.services import documents as svc
from app.services.storage import ObjectStore
from app.worker.tasks import ingest_document

router = APIRouter(prefix="/knowledge", tags=["knowledge"])

INLINE_TYPES = {"image/png", "image/jpeg", "image/webp", "application/pdf"}


@router.get("/documents", response_model=list[DocumentOut])
def list_documents(
    limit: int = Query(50, le=200), offset: int = 0, status: str | None = None,
    doc_type: str | None = None, q: str | None = Query(None, max_length=100),
    db: Session = Depends(get_db), org_id: str = Depends(current_org_id),
):
    return svc.list_documents(db, org_id, limit, offset, status, doc_type, q)


@router.get("/documents/{doc_id}", response_model=DocumentOut)
def get_document(
    doc_id: uuid.UUID, db: Session = Depends(get_db), org_id: str = Depends(current_org_id),
):
    try:
        return svc.get_document(db, org_id, doc_id)
    except svc.DocumentNotFound:
        raise HTTPException(404, "Document not found")


@router.get("/documents/{doc_id}/parsed")
def get_parsed(
    doc_id: uuid.UUID, db: Session = Depends(get_db),
    store: ObjectStore = Depends(get_store), org_id: str = Depends(current_org_id),
):
    try:
        doc = svc.get_document(db, org_id, doc_id)
    except svc.DocumentNotFound:
        raise HTTPException(404, "Document not found")
    if not doc.parsed_key:
        raise HTTPException(409, "Document has not been parsed yet")
    return json.loads(store.get(doc.parsed_key))


@router.get("/documents/{doc_id}/raw")
def get_raw(
    doc_id: uuid.UUID, db: Session = Depends(get_db),
    store: ObjectStore = Depends(get_store), org_id: str = Depends(current_org_id),
):
    try:
        doc = svc.get_document(db, org_id, doc_id)
    except svc.DocumentNotFound:
        raise HTTPException(404, "Document not found")
    data = store.get(doc.storage_key)
    disposition = "inline" if doc.content_type in INLINE_TYPES else "attachment"
    return Response(content=data, media_type=doc.content_type,
                    headers={"Content-Disposition": disposition})


@router.post("/ingest", response_model=DocumentOut, status_code=202)
def ingest(body: IngestRequest, request: Request, db: Session = Depends(get_db),
           user: User = Depends(require_role("engineer"))):
    """Queue parse + chunk + embed + index. Poll GET /documents/{id} for status."""
    org_id = user.org_id
    try:
        doc = svc.get_document(db, org_id, body.document_id)
    except svc.DocumentNotFound:
        raise HTTPException(404, "Document not found")
    doc.status = DocStatus.queued.value
    doc.error = None
    db.commit()                                    # commit BEFORE enqueueing
    try:
        ingest_document.delay(org_id, str(doc.id), body.strategy)
    except OperationalError:
        doc.status = DocStatus.failed.value
        doc.error = "Job queue unavailable"
        db.commit()
        raise HTTPException(503, "Job queue unavailable")
    audit.record(db, org_id=org_id, user=user, action="document_ingest_queued", resource_type="document",
                 resource_id=doc.id, request=request, detail={"strategy": body.strategy})
    return doc


@router.get("/documents/{doc_id}/chunks", response_model=list[ChunkOut])
def get_chunks(doc_id: uuid.UUID, limit: int = Query(100, le=500), offset: int = 0,
               db: Session = Depends(get_db), org_id: str = Depends(current_org_id)):
    try:
        return ingestion.list_chunks(db, org_id, doc_id, limit, offset)
    except svc.DocumentNotFound:
        raise HTTPException(404, "Document not found")


@router.delete("/documents/{doc_id}", status_code=204)
def delete_document(doc_id: uuid.UUID, request: Request, db: Session = Depends(get_db),
                    store: ObjectStore = Depends(get_store),
                    user: User = Depends(require_role("admin"))):
    try:
        filename = svc.delete_document(db, store, ai.get_vector_store(), user.org_id, doc_id)
    except svc.DocumentNotFound:
        raise HTTPException(404, "Document not found")
    audit.record(db, org_id=user.org_id, user=user, action="document_deleted", resource_type="document",
                 resource_id=doc_id, request=request, detail={"filename": filename})
