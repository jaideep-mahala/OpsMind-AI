# app/worker/tasks.py
import uuid

from app.db.session import SessionLocal
from app.services import ai, ingestion, investigations
from app.services.storage import object_store
from app.worker.celery_app import celery_app


@celery_app.task(name="ingest_document")
def ingest_document(org_id: str, document_id: str, strategy: str = "auto") -> str:
    with SessionLocal() as db:
        doc = ingestion.run_ingestion(
            db, object_store, ai.get_embedder(), ai.get_sparse_encoder(), ai.get_vector_store(),
            org_id, uuid.UUID(document_id), strategy,
        )
        return doc.status


@celery_app.task(name="run_investigation")
def run_investigation(org_id: str, investigation_id: str) -> str:
    with SessionLocal() as db:
        return investigations.run_investigation(db, org_id, uuid.UUID(investigation_id)).status