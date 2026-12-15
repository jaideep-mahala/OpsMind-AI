import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from kombu.exceptions import OperationalError
from sqlalchemy.orm import Session

from app.api.deps import current_org_id, get_db, require_role
from app.core.ratelimit import limit_user
from app.models import User
from app.schemas.investigation import AlertIn, DecisionIn, DecisionOut, InvestigationOut
from app.services import audit
from app.services import investigations as svc
from app.worker.tasks import run_investigation

router = APIRouter(prefix="/investigations", tags=["investigations"])


def _out(db: Session, inv) -> InvestigationOut:
    out = InvestigationOut.model_validate(inv)
    out.decisions = [DecisionOut.model_validate(d) for d in svc.list_decisions(db, inv.org_id, inv.id)]
    return out


@router.post("", response_model=InvestigationOut, status_code=202,
             dependencies=[Depends(limit_user("investigate", 5))])
def create(body: AlertIn, request: Request, db: Session = Depends(get_db),
           user: User = Depends(require_role("engineer"))):
    """Start an investigation. Poll GET /investigations/{id}: status and trace update as it runs."""
    org_id = user.org_id
    inv = svc.create_investigation(db, org_id, body.model_dump(mode="json"), user.id)
    try:
        run_investigation.delay(org_id, str(inv.id))
    except OperationalError:
        inv.status, inv.error = "failed", "Job queue unavailable"
        db.commit()
        raise HTTPException(503, "Job queue unavailable")
    audit.record(db, org_id=org_id, user=user, action="investigation_started", resource_type="investigation",
                 resource_id=inv.id, request=request, detail={"title": body.title})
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
def decide(inv_id: uuid.UUID, index: int, body: DecisionIn, request: Request,
           db: Session = Depends(get_db), user: User = Depends(require_role("engineer"))):
    """Record a human approve/reject on a recommended action. Nothing is executed."""
    try:
        row = svc.record_decision(db, user.org_id, inv_id, index, body.decision, body.note, user.email)
    except svc.InvestigationNotFound:
        raise HTTPException(404, "Investigation not found")
    except svc.InvalidAction as exc:
        raise HTTPException(409, str(exc))
    audit.record(db, org_id=user.org_id, user=user, action="action_decision", resource_type="investigation",
                 resource_id=inv_id, request=request, detail={"index": index, "decision": body.decision})
    return DecisionOut.model_validate(row)
