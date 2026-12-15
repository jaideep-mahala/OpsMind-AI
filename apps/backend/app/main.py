# app/main.py
import psycopg
import redis
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from qdrant_client import QdrantClient
from contextlib import asynccontextmanager

import logging

from app.services import ai

logger = logging.getLogger("opsmind")

from app.api.v1.router import api_router
from app.services.storage import object_store

from app.core.config import settings
from app.core import security

@asynccontextmanager
async def lifespan(app: FastAPI):
    security.assert_configured()
    object_store.ensure_bucket()
    try:
        ai.get_vector_store()       # loads the embedding model and ensures the Qdrant collection
        ai.get_reranker()
    except Exception:
        logger.exception("AI stack not ready at startup; will retry on first request")
    yield

app = FastAPI(title="OpsMind AI", version="0.1.0", lifespan=lifespan)
app.include_router(api_router, prefix="/api/v1")



def check_postgres() -> None:
    with psycopg.connect(settings.postgres_dsn, connect_timeout=3) as conn:
        conn.execute("SELECT 1")


def check_qdrant() -> None:
    QdrantClient(url=settings.qdrant_url, timeout=3).get_collections()


def check_redis() -> None:
    redis.Redis.from_url(settings.redis_url, socket_connect_timeout=3).ping()

def check_minio() -> None:
    object_store.client.bucket_exists(object_store.bucket)

def check_llm() -> None:
    ai.get_llm().health() 


@app.get("/api/v1/health")
def health():
    """Liveness: is the API process itself up?"""
    return {"status": "ok"}


@app.get("/api/v1/health/ready")
def ready():
    """Readiness: can the API reach every dependency?"""
    checks = {"postgres": check_postgres, "qdrant": check_qdrant, "redis": check_redis, "minio": check_minio}
    results, healthy = {}, True
    for name, fn in checks.items():
        try:
            fn()
            results[name] = "ok"
        except Exception as e:
            results[name] = f"error: {type(e).__name__}"
            healthy = False
    return JSONResponse(results, status_code=200 if healthy else 503)