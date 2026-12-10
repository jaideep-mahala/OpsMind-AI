# app/api/v1/endpoints/documents.py
from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile
from opsmind_ai.ingestion.parsers import UnsupportedFileType
from sqlalchemy.orm import Session

from app.api.deps import current_org_id, get_db, get_store
from app.models import DocType
from app.schemas.document import UploadResponse
from app.services import documents as svc
from app.services.storage import ObjectStore

router = APIRouter(prefix="/documents", tags=["documents"])
MAX_UPLOAD_BYTES = 25 * 1024 * 1024


@router.post("/upload", response_model=UploadResponse, status_code=201)
def upload(
    response: Response,
    file: UploadFile = File(...),
    doc_type: DocType = Form(DocType.other),
    db: Session = Depends(get_db),
    store: ObjectStore = Depends(get_store),
    org_id: str = Depends(current_org_id),
):
    data = file.file.read(MAX_UPLOAD_BYTES + 1)   # never read unbounded input
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "File exceeds the 25 MB limit")
    if not data:
        raise HTTPException(400, "File is empty")
    try:
        doc, duplicate = svc.upload_document(
            db, store, org_id=org_id, filename=file.filename or "unnamed",
            content_type=file.content_type or "application/octet-stream",
            data=data, doc_type=doc_type.value,
        )
    except UnsupportedFileType:
        raise HTTPException(415, "Unsupported file type")
    if duplicate:
        response.status_code = 200
    return UploadResponse(document=doc, duplicate=duplicate)