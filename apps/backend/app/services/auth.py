import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core import security
from app.core.config import settings
from app.models import Organization, RefreshToken, User

GRACE_SECONDS = 10      # two tabs refreshing at once must not look like token theft


class AuthError(Exception):
    pass


class EmailTaken(Exception):
    pass


def normalize_email(email: str) -> str:
    return email.strip().lower()


def _email_exists(db: Session, email: str) -> bool:
    return db.scalar(select(User.id).where(User.email == normalize_email(email))) is not None


def create_user(db: Session, org_id: str, email: str, password: str, role: str) -> User:
    if _email_exists(db, email):
        raise EmailTaken(email)
    user = User(org_id=org_id, email=normalize_email(email),
                password_hash=security.hash_password(password), role=role)
    db.add(user)
    db.commit()
    return user


def create_org_with_admin(db: Session, org_name: str, email: str, password: str) -> User:
    if _email_exists(db, email):
        raise EmailTaken(email)
    org = Organization(id=f"org-{uuid.uuid4().hex[:12]}", name=org_name.strip())
    db.add(org)
    db.flush()
    user = User(org_id=org.id, email=normalize_email(email),
                password_hash=security.hash_password(password), role="admin")
    db.add(user)
    db.commit()
    return user


def authenticate(db: Session, email: str, password: str) -> User:
    user = db.scalar(select(User).where(User.email == normalize_email(email)))
    if user is None:
        security.burn_password_check(password)
        raise AuthError("Invalid email or password")
    if not security.verify_password(password, user.password_hash) or not user.is_active:
        raise AuthError("Invalid email or password")
    user.last_login_at = datetime.now(timezone.utc)
    db.commit()
    return user


def issue_tokens(db: Session, user: User) -> tuple[str, int, str]:
    access, expires = security.create_access_token(user.id)
    raw, digest = security.new_refresh_token()
    db.add(RefreshToken(user_id=user.id, token_hash=digest,
                        expires_at=datetime.now(timezone.utc) + timedelta(days=settings.refresh_token_days)))
    db.commit()
    return access, expires, raw


def revoke_all(db: Session, user_id: uuid.UUID) -> None:
    db.execute(update(RefreshToken)
               .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
               .values(revoked_at=datetime.now(timezone.utc)))
    db.commit()


def revoke_refresh(db: Session, raw: str) -> None:
    token = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == security.hash_token(raw)))
    if token and token.revoked_at is None:
        token.revoked_at = datetime.now(timezone.utc)
        db.commit()


def rotate_refresh(db: Session, raw: str) -> tuple[User, str, int, str | None]:
    """Returns (user, access_token, expires_in, new_refresh_token_or_None)."""
    now = datetime.now(timezone.utc)
    token = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == security.hash_token(raw)))
    if token is None or token.expires_at < now:
        raise AuthError("Session expired")
    user = db.get(User, token.user_id)
    if user is None or not user.is_active:
        raise AuthError("Session expired")
    if token.revoked_at is not None:
        if (now - token.revoked_at).total_seconds() <= GRACE_SECONDS:
            access, expires = security.create_access_token(user.id)
            return user, access, expires, None          # concurrent refresh: cookie was already rotated
        revoke_all(db, user.id)                          # an old token came back: assume it was stolen
        raise AuthError("Session expired")
    token.revoked_at = now
    db.commit()
    access, expires, new_raw = issue_tokens(db, user)
    return user, access, expires, new_raw
