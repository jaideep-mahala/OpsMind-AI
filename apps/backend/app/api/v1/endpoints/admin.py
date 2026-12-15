import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_role
from app.api.v1.endpoints.auth import user_out
from app.models import AuditLog, User
from app.schemas.auth import AuditOut, UserCreate, UserOut, UserUpdate
from app.services import audit, auth

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/users", response_model=list[UserOut])
def list_users(admin: User = Depends(require_role("admin")), db: Session = Depends(get_db)):
    rows = db.scalars(select(User).where(User.org_id == admin.org_id).order_by(User.created_at))
    return [user_out(db, u) for u in rows]


@router.post("/users", response_model=UserOut, status_code=201)
def create_user(body: UserCreate, request: Request, admin: User = Depends(require_role("admin")),
                db: Session = Depends(get_db)):
    try:
        user = auth.create_user(db, admin.org_id, body.email, body.password, body.role)
    except auth.EmailTaken:
        raise HTTPException(409, "That email is already registered")
    audit.record(db, org_id=admin.org_id, user=admin, action="user_created", resource_type="user",
                 resource_id=user.id, request=request, detail={"email": user.email, "role": user.role})
    return user_out(db, user)


@router.patch("/users/{user_id}", response_model=UserOut)
def update_user(user_id: uuid.UUID, body: UserUpdate, request: Request,
                admin: User = Depends(require_role("admin")), db: Session = Depends(get_db)):
    target = db.scalar(select(User).where(User.id == user_id, User.org_id == admin.org_id))
    if target is None:
        raise HTTPException(404, "User not found")
    if target.id == admin.id and (body.is_active is False or (body.role and body.role != "admin")):
        raise HTTPException(409, "You cannot demote or deactivate yourself")   # also prevents a lock-out
    if body.role:
        target.role = body.role
    if body.is_active is not None:
        target.is_active = body.is_active
    db.commit()
    if body.is_active is False:
        auth.revoke_all(db, target.id)                  # kill their sessions immediately
    audit.record(db, org_id=admin.org_id, user=admin, action="user_updated", resource_type="user",
                 resource_id=target.id, request=request, detail=body.model_dump(exclude_none=True))
    return user_out(db, target)


@router.get("/audit", response_model=list[AuditOut])
def audit_log(limit: int = Query(50, le=200), offset: int = 0, action: str | None = None,
              admin: User = Depends(require_role("admin")), db: Session = Depends(get_db)):
    stmt = select(AuditLog).where(AuditLog.org_id == admin.org_id)
    if action:
        stmt = stmt.where(AuditLog.action == action)
    return list(db.scalars(stmt.order_by(AuditLog.created_at.desc()).limit(limit).offset(offset)))
