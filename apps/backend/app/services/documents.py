# app/services/documents.py
import hashlib
import json
import logging
import uuid
from dataclasses import asdict

from opsmind_ai.ingestion.parsers import UnsupportedFileType, is_supported, parse_file
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import DocStatus, Document
from app.services.storage import ObjectStore

logger = logging.getLogger("opsmind")


class DocumentNotFound(Exception):
    pass


def upload_document(
    db: Session, store: ObjectStore, *, org_id: str, filename: str,
    content_type: str, data: bytes, doc_type: str,
) -> tuple[Document, bool]:
    """Returns (document, is_duplicate)."""
    if not is_supported(filename):
        raise UnsupportedFileType(filename)

    sha256 = hashlib.sha256(data).hexdigest()
    existing = db.scalar(
        select(Document).where(Document.org_id == org_id, Document.sha256 == sha256)
    )
    if existing:
        return existing, True

    last_version = db.scalar(
        select(func.max(Document.version)).where(
            Document.org_id == org_id, Document.filename == filename
        )
    ) or 0

    doc_id = uuid.uuid4()
    suffix = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    # Never put the user's filename in the storage path: it's untrusted input.
    storage_key = f"{org_id}/raw/{doc_id}{suffix}"

    store.put(storage_key, data, content_type)   # file first, then the DB row
    doc = Document(
        id=doc_id, org_id=org_id, filename=filename, doc_type=doc_type,
        content_type=content_type, size_bytes=len(data), sha256=sha256,
        version=last_version + 1, storage_key=storage_key,
    )
    db.add(doc)
    db.commit()
    return doc, False


def get_document(db: Session, org_id: str, doc_id: uuid.UUID) -> Document:
    doc = db.scalar(select(Document).where(Document.id == doc_id, Document.org_id == org_id))
    if not doc:
        raise DocumentNotFound(str(doc_id))
    return doc


def list_documents(db: Session, org_id: str, limit: int, offset: int, status=None,
                   doc_type=None, q=None) -> list[Document]:
    stmt = select(Document).where(Document.org_id == org_id)
    if status:
        stmt = stmt.where(Document.status == status)
    if doc_type:
        stmt = stmt.where(Document.doc_type == doc_type)
    if q:
        stmt = stmt.where(Document.filename.icontains(q, autoescape=True))
    return list(db.scalars(stmt.order_by(Document.created_at.desc()).limit(limit).offset(offset)))


def delete_document(db: Session, store: ObjectStore, vstore, org_id: str, doc_id: uuid.UUID) -> str:
    """Order matters: index first (a leftover vector would keep serving this document's text in
    answers), then the database row (chunks cascade), then the files (an orphan file is harmless)."""
    doc = get_document(db, org_id, doc_id)
    filename, keys = doc.filename, [k for k in (doc.storage_key, doc.parsed_key) if k]
    vstore.delete_document(org_id, doc.id)
    db.delete(doc)
    db.commit()
    for key in keys:
        try:
            store.remove(key)
        except Exception:
            logger.warning("could not remove object %s", key)
    return filename


def parse_document(db: Session, store: ObjectStore, org_id: str, doc_id: uuid.UUID) -> Document:
    doc = get_document(db, org_id, doc_id)
    doc.status = DocStatus.parsing.value
    db.commit()
    try:
        parsed = parse_file(doc.filename, store.get(doc.storage_key))
        parsed_key = f"{org_id}/parsed/{doc.id}.json"
        store.put(parsed_key, json.dumps(asdict(parsed)).encode(), "application/json")
        doc.parsed_key = parsed_key
        doc.page_count = parsed.metadata.get("page_count")
        doc.char_count = len(parsed.full_text)
        doc.parse_info = parsed.metadata
        doc.status = DocStatus.parsed.value
        doc.error = None
    except Exception as exc:
        doc.status = DocStatus.failed.value
        doc.error = f"{type(exc).__name__}: {exc}"[:500]
    db.commit()
    return doc