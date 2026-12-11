# app/api/v1/endpoints/knowledge.py
import json
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from kombu.exceptions import OperationalError

from app.models import DocStatus
from app.schemas.document import ChunkOut, DocumentOut, IngestRequest
from app.services import ingestion
from app.worker.tasks import ingest_document
from app.api.deps import current_org_id, get_db, get_store
from app.schemas.document import DocumentOut, IngestRequest
from app.services import documents as svc
from app.services.storage import ObjectStore

router = APIRouter(prefix="/knowledge", tags=["knowledge"])


@router.get("/documents", response_model=list[DocumentOut])
def list_documents(
    limit: int = Query(50, le=200), offset: int = 0,
    db: Session = Depends(get_db), org_id: str = Depends(current_org_id),
):
    return svc.list_documents(db, org_id, limit, offset)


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



@router.post("/ingest", response_model=DocumentOut, status_code=202)
def ingest(body: IngestRequest, db: Session = Depends(get_db),
           org_id: str = Depends(current_org_id)):
    """Queue parse + chunk + embed + index. Poll GET /documents/{id} for status."""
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
    return doc

@router.get("/documents/{doc_id}/chunks", response_model=list[ChunkOut])
def get_chunks(doc_id: uuid.UUID, limit: int = Query(100, le=500), offset: int = 0,
               db: Session = Depends(get_db), org_id: str = Depends(current_org_id)):
    try:
        return ingestion.list_chunks(db, org_id, doc_id, limit, offset)
    except svc.DocumentNotFound:
        raise HTTPException(404, "Document not found")