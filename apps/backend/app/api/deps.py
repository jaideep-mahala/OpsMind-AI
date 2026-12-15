import uuid
from collections.abc import Iterator

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.security import decode_access_token
from app.db.session import SessionLocal
from app.models import User
from app.services.storage import ObjectStore, object_store

ROLE_ORDER = {"viewer": 0, "engineer": 1, "admin": 2}
_bearer = HTTPBearer(auto_error=False)


def get_db() -> Iterator[Session]:
    with SessionLocal() as db:
        yield db


def get_store() -> ObjectStore:
    return object_store


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(401, detail, headers={"WWW-Authenticate": "Bearer"})


def get_current_user(creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
                     db: Session = Depends(get_db)) -> User:
    if creds is None:
        raise _unauthorized("Not authenticated")
    try:
        user_id = uuid.UUID(decode_access_token(creds.credentials)["sub"])
    except (jwt.PyJWTError, ValueError, KeyError):
        raise _unauthorized("Invalid or expired token")
    user = db.get(User, user_id)          # role, org and active flag always come from the database
    if user is None or not user.is_active:
        raise _unauthorized("Invalid or expired token")
    return user


def current_org_id(user: User = Depends(get_current_user)) -> str:
    """Stage 1 promised this would change: the tenant is now the signed-in user's organization."""
    return user.org_id


def require_role(minimum: str):
    def dependency(user: User = Depends(get_current_user)) -> User:
        if ROLE_ORDER[user.role] < ROLE_ORDER[minimum]:
            raise HTTPException(403, "Your role does not allow this action")
        return user
    return dependency
