# app/api/v1/endpoints/knowledge.py
import json
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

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


@router.post("/ingest", response_model=DocumentOut)
def ingest(
    body: IngestRequest, db: Session = Depends(get_db),
    store: ObjectStore = Depends(get_store), org_id: str = Depends(current_org_id),
):
    """Stage 1: parse only. Stage 2 extends this to chunk + embed + index."""
    try:
        return svc.parse_document(db, store, org_id, body.document_id)
    except svc.DocumentNotFound:
        raise HTTPException(404, "Document not found")