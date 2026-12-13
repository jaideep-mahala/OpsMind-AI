# ai-engine/src/opsmind_ai/embeddings/embedder.py
import re

import numpy as np

_BGE_QUERY = "Represent this sentence for searching relevant passages: "

PRESETS = {
    "BAAI/bge-small-en-v1.5": {"query_prefix": _BGE_QUERY, "doc_prefix": ""},
    "BAAI/bge-base-en-v1.5": {"query_prefix": _BGE_QUERY, "doc_prefix": ""},
    "intfloat/e5-base-v2": {"query_prefix": "query: ", "doc_prefix": "passage: "},
}


def collection_name_for(model_name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", model_name.split("/")[-1].lower()).strip("-")
    return f"opsmind-chunks-{slug}-v2"      # v2 = named dense + bm25 vectors


class Embedder:
    def __init__(self, model_name: str = "BAAI/bge-small-en-v1.5", device: str | None = None):
        from sentence_transformers import SentenceTransformer   # lazy: torch loads on first use

        self.model_name = model_name
        self.model = SentenceTransformer(model_name, device=device)
        self.model.max_seq_length = min(self.model.max_seq_length or 512, 512)
        preset = PRESETS.get(model_name, {})
        self.query_prefix = preset.get("query_prefix", "")
        self.doc_prefix = preset.get("doc_prefix", "")

    @property
    def dim(self) -> int:
        return self.model.get_sentence_embedding_dimension()

    def _encode(self, texts: list[str], batch_size: int = 32) -> np.ndarray:
        return self.model.encode(texts, batch_size=batch_size, normalize_embeddings=True,
                                 convert_to_numpy=True, show_progress_bar=False)

    def embed_documents(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, self.dim))
        return self._encode([self.doc_prefix + t for t in texts])

    def embed_query(self, query: str) -> np.ndarray:
        return self._encode([self.query_prefix + query])[0]