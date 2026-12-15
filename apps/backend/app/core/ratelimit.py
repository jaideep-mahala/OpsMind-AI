import logging
import time

import redis
from fastapi import Depends, HTTPException, Request

from app.api.deps import get_current_user
from app.core.config import settings
from app.models import User

logger = logging.getLogger("opsmind")
_client = redis.Redis.from_url(settings.redis_url, socket_connect_timeout=1, socket_timeout=1)


def check_rate(key: str, limit: int, window: int) -> None:
    """Fixed-window counter in Redis. Fails open: a Redis outage must not lock everyone out."""
    if not settings.rate_limit_enabled:
        return
    bucket = int(time.time() // window)
    redis_key = f"rl:{key}:{bucket}"
    try:
        count = _client.incr(redis_key)
        if count == 1:
            _client.expire(redis_key, window + 1)
    except redis.RedisError:
        logger.warning("rate limiter unavailable; allowing request")
        return
    if count > limit:
        retry = window - int(time.time()) % window
        raise HTTPException(429, "Too many requests. Please slow down.", headers={"Retry-After": str(retry)})


def limit_user(name: str, limit: int, window: int = 60):
    def dependency(user: User = Depends(get_current_user)) -> None:
        check_rate(f"{name}:{user.id}", limit, window)
    return dependency


def limit_ip(name: str, limit: int, window: int = 60):
    def dependency(request: Request) -> None:
        check_rate(f"{name}:{request.client.host if request.client else 'unknown'}", limit, window)
    return dependency
