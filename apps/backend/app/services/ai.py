# app/services/ai.py
from functools import lru_cache

from opsmind_ai.embeddings import Embedder, SparseEncoder, collection_name_for
from opsmind_ai.vectorstore import VectorStore
from opsmind_ai.llm import OllamaProvider

from app.core.config import settings


@lru_cache(maxsize=1)
def get_embedder() -> Embedder:
    return Embedder(settings.embedding_model, device=settings.embedding_device)


@lru_cache(maxsize=1)
def get_sparse_encoder() -> SparseEncoder:
    return SparseEncoder()


@lru_cache(maxsize=1)
def get_reranker():
    if not settings.rerank_enabled:
        return None
    from opsmind_ai.retrieval import CrossEncoderReranker
    return CrossEncoderReranker(settings.rerank_model, device=settings.embedding_device)


@lru_cache(maxsize=1)
def get_vector_store() -> VectorStore:
    embedder = get_embedder()
    store = VectorStore(settings.qdrant_url, collection_name_for(embedder.model_name), embedder.dim)
    store.ensure_collection()
    return store

@lru_cache(maxsize=1)
def get_llm() -> OllamaProvider:
    return OllamaProvider(settings.ollama_base_url, settings.llm_model,
                          num_ctx=settings.llm_num_ctx, timeout=settings.llm_timeout_seconds)