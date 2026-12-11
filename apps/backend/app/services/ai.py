# app/services/ai.py
from functools import lru_cache

from opsmind_ai.embeddings import Embedder, collection_name_for
from opsmind_ai.vectorstore import VectorStore

from app.core.config import settings


@lru_cache(maxsize=1)
def get_embedder() -> Embedder:
    return Embedder(settings.embedding_model, device=settings.embedding_device)


@lru_cache(maxsize=1)
def get_vector_store() -> VectorStore:
    embedder = get_embedder()
    store = VectorStore(settings.qdrant_url, collection_name_for(embedder.model_name), embedder.dim)
    store.ensure_collection()
    return store