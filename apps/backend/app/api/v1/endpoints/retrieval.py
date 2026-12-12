# app/api/v1/endpoints/retrieval.py
from dataclasses import asdict

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import current_org_id, get_db
from app.schemas.chat import EvidenceOut, SearchRequest
from app.services import rag

router = APIRouter(prefix="/retrieval", tags=["retrieval"])


@router.post("/search", response_model=list[EvidenceOut])
def search(body: SearchRequest, db: Session = Depends(get_db),
           org_id: str = Depends(current_org_id)):
    retriever = rag.build_retriever(db, org_id)
    doc_types = [t.value for t in body.doc_types] if body.doc_types else None
    evidence = retriever.retrieve(body.query, org_id, top_k=body.top_k, doc_types=doc_types)
    return [EvidenceOut(**asdict(e)) for e in evidence]