import time

import jwt
import pytest

from app.core import security
from app.core.config import settings


@pytest.fixture(autouse=True)
def secret(monkeypatch):
    monkeypatch.setattr(settings, "jwt_secret", "x" * 40)


def test_password_hashing_roundtrip():
    hashed = security.hash_password("correct horse battery")
    assert hashed != "correct horse battery" and security.verify_password("correct horse battery", hashed)
    assert not security.verify_password("wrong", hashed)
    assert not security.verify_password("anything", "not-a-hash")


def test_access_token_roundtrip():
    import uuid
    uid = uuid.uuid4()
    token, expires = security.create_access_token(uid)
    assert security.decode_access_token(token)["sub"] == str(uid) and expires == 15 * 60


def test_expired_and_tampered_tokens_are_rejected(monkeypatch):
    import uuid
    token, _ = security.create_access_token(uuid.uuid4())
    with pytest.raises(jwt.InvalidTokenError):
        security.decode_access_token(token[:-2] + ("AA" if not token.endswith("AA") else "BB"))
    monkeypatch.setattr(settings, "access_token_minutes", -1)
    expired, _ = security.create_access_token(uuid.uuid4())
    with pytest.raises(jwt.ExpiredSignatureError):
        security.decode_access_token(expired)


def test_alg_none_and_wrong_type_tokens_are_rejected():
    exp = int(time.time()) + 600
    forged = jwt.encode({"sub": "x", "type": "access", "exp": exp}, "", algorithm="none")
    with pytest.raises(jwt.InvalidTokenError):
        security.decode_access_token(forged)
    wrong_type = jwt.encode({"sub": "x", "type": "refresh", "exp": exp}, "x" * 40, algorithm="HS256")
    with pytest.raises(jwt.InvalidTokenError):
        security.decode_access_token(wrong_type)


def test_short_secret_is_refused(monkeypatch):
    monkeypatch.setattr(settings, "jwt_secret", "short")
    with pytest.raises(RuntimeError):
        security.assert_configured()
