from collections.abc import Callable
from dataclasses import dataclass, field

from .fusion import rrf_scores

ParentLookup = Callable[[list[str]], dict[str, str]]   # parent chunk ids -> parent text
MODES = ("dense", "sparse", "hybrid")


@dataclass
class Evidence:
    n: int
    chunk_id: str
    document_id: str
    filename: str
    doc_type: str
    heading: str | None
    page: int | None
    score: float                # the final ranking score (meaning depends on mode, see below)
    matched_text: str
    context: str
    parent_id: str | None = None
    meta: dict = field(default_factory=dict)
    dense_score: float | None = None    # cosine similarity (0..1), always filled in
    sparse_score: float | None = None   # raw BM25, only if BM25 found it
    rerank_score: float | None = None   # cross-encoder probability (0..1), if reranked


@dataclass
class Candidate:
    id: str
    payload: dict
    dense: float | None = None
    sparse: float | None = None
    rank_score: float = 0.0
    rerank: float | None = None


def _rerank_text(payload: dict) -> str:
    header = " > ".join(p for p in (payload.get("filename"), payload.get("heading")) if p)
    return f"{header}\n{payload['text']}" if header else payload["text"]


class Retriever:
    def __init__(self, embedder, store, parent_lookup: ParentLookup | None = None, *,
                 sparse_encoder=None, reranker=None, mode: str = "dense",
                 rrf_k: int = 60, rerank_candidates: int = 30):
        self.embedder, self.store, self.parent_lookup = embedder, store, parent_lookup
        self.sparse, self.reranker = sparse_encoder, reranker
        self.mode, self.rrf_k, self.rerank_candidates = mode, rrf_k, rerank_candidates

    def _candidates(self, query: str, org_id: str, limit: int, mode: str,
                    doc_types, time_window) -> list[Candidate]:
        flt = {k: v for k, v in {"doc_types": doc_types, "time_window": time_window}.items()
               if v is not None}
        qvec = self.embedder.embed_query(query)

        dense_hits, sparse_hits = [], []
        if mode in ("dense", "hybrid"):
            dense_hits = self.store.search(qvec, org_id, limit=limit, **flt)
        if mode in ("sparse", "hybrid"):
            if self.sparse is None:
                raise ValueError("sparse/hybrid retrieval needs a sparse_encoder")
            sparse_hits = self.store.search_sparse(self.sparse.encode_query(query), org_id,
                                                   limit=limit, **flt)

        by_id: dict[str, Candidate] = {}
        for h in dense_hits:
            by_id[h.id] = Candidate(h.id, h.payload, dense=h.score)
        for h in sparse_hits:
            by_id.setdefault(h.id, Candidate(h.id, h.payload)).sparse = h.score

        missing = [i for i, c in by_id.items() if c.dense is None]
        if missing:     # found only by BM25: fetch the cosine so the gate and the UI have it
            for i, s in self.store.dense_scores(missing, qvec).items():
                by_id[i].dense = s

        if mode == "hybrid":
            fused = rrf_scores([[h.id for h in dense_hits], [h.id for h in sparse_hits]],
                               k=self.rrf_k)
            for i, c in by_id.items():
                c.rank_score = fused[i]
        else:
            for c in by_id.values():
                c.rank_score = (c.dense if mode == "dense" else c.sparse) or 0.0
        return sorted(by_id.values(), key=lambda c: c.rank_score, reverse=True)

    def retrieve(self, query: str, org_id: str, *, top_k: int = 5, candidate_k: int = 20,
                 doc_types: list[str] | None = None, time_window=None,
                 mode: str | None = None, rerank: bool | None = None) -> list[Evidence]:
        mode = mode or self.mode
        if mode not in MODES:
            raise ValueError(f"Unknown retrieval mode: {mode}")
        if rerank is None:
            use_rerank = self.reranker is not None
        elif rerank and self.reranker is None:
            raise ValueError("Reranking requested but no reranker is configured")
        else:
            use_rerank = rerank

        candidates = self._candidates(query, org_id, candidate_k, mode, doc_types, time_window)
        if use_rerank and candidates:
            pool = candidates[: self.rerank_candidates]
            for c, s in zip(pool, self.reranker.score(query, [_rerank_text(c.payload) for c in pool])):
                c.rerank = s
            candidates = sorted(pool, key=lambda c: c.rerank, reverse=True)

        parent_ids = sorted({c.payload["parent_id"] for c in candidates if c.payload.get("parent_id")})
        parents = self.parent_lookup(parent_ids) if (self.parent_lookup and parent_ids) else {}

        evidence: list[Evidence] = []
        seen: set[str] = set()
        for c in candidates:                              # best-first
            p = c.payload
            key = p.get("parent_id") or p["chunk_id"]
            if key in seen:
                continue
            seen.add(key)
            context = parents.get(p["parent_id"], p["text"]) if p.get("parent_id") else p["text"]
            evidence.append(Evidence(
                n=len(evidence) + 1, chunk_id=p["chunk_id"], document_id=p["document_id"],
                filename=p["filename"], doc_type=p["doc_type"], heading=p.get("heading"),
                page=p.get("page"),
                score=c.rerank if c.rerank is not None else c.rank_score,
                matched_text=p["text"], context=context, parent_id=p.get("parent_id"),
                meta={k: p[k] for k in ("symbol", "ts_start", "ts_end") if k in p},
                dense_score=c.dense, sparse_score=c.sparse, rerank_score=c.rerank,
            ))
            if len(evidence) == top_k:
                break
        return evidence
