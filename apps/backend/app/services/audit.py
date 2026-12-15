import uuid

from fastapi import Request
from sqlalchemy.orm import Session

from app.models import AuditLog, User


def record(db: Session, *, org_id: str, action: str, user: User | None = None,
           resource_type: str | None = None, resource_id: uuid.UUID | str | None = None,
           request: Request | None = None, detail: dict | None = None) -> None:
    """Never put secrets (passwords, tokens) in `detail`."""
    db.add(AuditLog(
        org_id=org_id, user_id=user.id if user else None, user_email=user.email if user else None,
        action=action, resource_type=resource_type,
        resource_id=str(resource_id) if resource_id else None,
        ip=request.client.host if request and request.client else None, detail=detail or {},
    ))
    db.commit()
