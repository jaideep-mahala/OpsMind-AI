from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db
from app.core.config import settings
from app.core.ratelimit import check_rate, limit_ip
from app.models import Organization, User
from app.schemas.auth import LoginIn, SignupIn, TokenOut, UserOut
from app.services import audit, auth

router = APIRouter(prefix="/auth", tags=["auth"])
COOKIE, COOKIE_PATH = "refresh_token", "/api/v1/auth"


def user_out(db: Session, user: User) -> UserOut:
    org = db.get(Organization, user.org_id)
    return UserOut(id=user.id, email=user.email, role=user.role, org_id=user.org_id,
                   org_name=org.name if org else user.org_id, is_active=user.is_active)


def _set_cookie(response: Response, raw: str) -> None:
    response.set_cookie(COOKIE, raw, max_age=settings.refresh_token_days * 86400, httponly=True,
                        secure=settings.cookie_secure, samesite="strict", path=COOKIE_PATH)


@router.post("/signup", response_model=TokenOut, status_code=201)
def signup(body: SignupIn, request: Request, response: Response, db: Session = Depends(get_db),
           _: None = Depends(limit_ip("signup", 5, 3600))):
    """Creates a new organization with you as its admin."""
    if not settings.allow_signup:
        raise HTTPException(403, "Sign-up is disabled")
    try:
        user = auth.create_org_with_admin(db, body.org_name, body.email, body.password)
    except auth.EmailTaken:
        raise HTTPException(409, "That email is already registered")
    access, expires, raw = auth.issue_tokens(db, user)
    _set_cookie(response, raw)
    audit.record(db, org_id=user.org_id, user=user, action="signup", request=request)
    return TokenOut(access_token=access, expires_in=expires, user=user_out(db, user))


@router.post("/login", response_model=TokenOut)
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db),
          _: None = Depends(limit_ip("login", 20, 60))):
    email = auth.normalize_email(body.email)
    check_rate(f"login-email:{email}", 8, 60)
    try:
        user = auth.authenticate(db, email, body.password)
    except auth.AuthError:
        audit.record(db, org_id="-", action="login_failed", request=request, detail={"email": email})
        raise HTTPException(401, "Invalid email or password")
    access, expires, raw = auth.issue_tokens(db, user)
    _set_cookie(response, raw)
    audit.record(db, org_id=user.org_id, user=user, action="login", request=request)
    return TokenOut(access_token=access, expires_in=expires, user=user_out(db, user))


@router.post("/refresh", response_model=TokenOut)
def refresh(request: Request, response: Response, db: Session = Depends(get_db)):
    raw = request.cookies.get(COOKIE)
    if not raw:
        raise HTTPException(401, "Not signed in")
    try:
        user, access, expires, new_raw = auth.rotate_refresh(db, raw)
    except auth.AuthError:
        failed = JSONResponse({"detail": "Session expired"}, status_code=401)
        failed.delete_cookie(COOKIE, path=COOKIE_PATH)
        return failed
    if new_raw:
        _set_cookie(response, new_raw)
    return TokenOut(access_token=access, expires_in=expires, user=user_out(db, user))


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    raw = request.cookies.get(COOKIE)
    if raw:
        auth.revoke_refresh(db, raw)
    response.delete_cookie(COOKIE, path=COOKIE_PATH)


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return user_out(db, user)
