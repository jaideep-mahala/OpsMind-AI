# app/api/deps.py
from collections.abc import Iterator

from sqlalchemy.orm import Session

from app.db.session import SessionLocal
from app.services.storage import ObjectStore, object_store


def get_db() -> Iterator[Session]:
    with SessionLocal() as db:
        yield db


def get_store() -> ObjectStore:
    return object_store


def current_org_id() -> str:
    # Stage 8 replaces this with the organization from the user's JWT.
    return "default"