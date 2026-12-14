import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from kombu.exceptions import OperationalError
from sqlalchemy.orm import Session

from app.api.deps import current_org_id, get_db
from app.schemas.investigation import AlertIn, DecisionIn, DecisionOut, InvestigationOut
from app.services import investigations as svc
from app.worker.tasks import run_investigation

router = APIRouter(prefix="/investigations", tags=["investigations"])


def _out(db: Session, inv) -> InvestigationOut:
    out = InvestigationOut.model_validate(inv)
    out.decisions = [DecisionOut.model_validate(d) for d in svc.list_decisions(db, inv.org_id, inv.id)]
    return out


@router.post("", response_model=InvestigationOut, status_code=202)
def create(body: AlertIn, db: Session = Depends(get_db), org_id: str = Depends(current_org_id)):
    """Start an investigation. Poll GET /investigations/{id}: status and trace update as it runs."""
    inv = svc.create_investigation(db, org_id, body.model_dump(mode="json"))
    try:
        run_investigation.delay(org_id, str(inv.id))
    except OperationalError:
        inv.status, inv.error = "failed", "Job queue unavailable"
        db.commit()
        raise HTTPException(503, "Job queue unavailable")
    return _out(db, inv)


@router.get("", response_model=list[InvestigationOut])
def list_all(limit: int = Query(20, le=100), offset: int = 0, db: Session = Depends(get_db),
             org_id: str = Depends(current_org_id)):
    return [_out(db, i) for i in svc.list_investigations(db, org_id, limit, offset)]


@router.get("/{inv_id}", response_model=InvestigationOut)
def get(inv_id: uuid.UUID, db: Session = Depends(get_db), org_id: str = Depends(current_org_id)):
    try:
        return _out(db, svc.get_investigation(db, org_id, inv_id))
    except svc.InvestigationNotFound:
        raise HTTPException(404, "Investigation not found")


@router.post("/{inv_id}/actions/{index}/decision", response_model=DecisionOut)
def decide(inv_id: uuid.UUID, index: int, body: DecisionIn, db: Session = Depends(get_db),
           org_id: str = Depends(current_org_id)):
    """Record a human approve/reject on a recommended action. Nothing is executed."""
    try:
        return DecisionOut.model_validate(svc.record_decision(db, org_id, inv_id, index, body.decision, body.note))
    except svc.InvestigationNotFound:
        raise HTTPException(404, "Investigation not found")
    except svc.InvalidAction as exc:
        raise HTTPException(409, str(exc))
