# ai-engine/src/opsmind_ai/retrieval/retriever.py
from collections.abc import Callable
from dataclasses import dataclass, field

ParentLookup = Callable[[list[str]], dict[str, str]]   # parent chunk ids -> parent text


@dataclass
class Evidence:
    n: int                      # citation number the LLM will use
    chunk_id: str
    document_id: str
    filename: str
    doc_type: str
    heading: str | None
    page: int | None
    score: float                # cosine similarity from Qdrant
    matched_text: str           # the chunk that matched the query
    context: str                # what the LLM sees (the parent, if there is one)
    parent_id: str | None = None
    meta: dict = field(default_factory=dict)


class Retriever:
    def __init__(self, embedder, store, parent_lookup: ParentLookup | None = None):
        self.embedder = embedder
        self.store = store
        self.parent_lookup = parent_lookup

    def retrieve(self, query: str, org_id: str, *, top_k: int = 5, candidate_k: int = 20,
                 doc_types: list[str] | None = None) -> list[Evidence]:
        hits = self.store.search(self.embedder.embed_query(query), org_id,
                                 limit=candidate_k, doc_types=doc_types)
        parent_ids = sorted({h.payload["parent_id"] for h in hits if h.payload.get("parent_id")})
        parents = self.parent_lookup(parent_ids) if (self.parent_lookup and parent_ids) else {}

        evidence: list[Evidence] = []
        seen: set[str] = set()
        for hit in hits:                                  # already sorted best-first
            p = hit.payload
            key = p.get("parent_id") or p["chunk_id"]
            if key in seen:
                continue
            seen.add(key)
            context = parents.get(p["parent_id"], p["text"]) if p.get("parent_id") else p["text"]
            evidence.append(Evidence(
                n=len(evidence) + 1, chunk_id=p["chunk_id"], document_id=p["document_id"],
                filename=p["filename"], doc_type=p["doc_type"], heading=p.get("heading"),
                page=p.get("page"), score=hit.score, matched_text=p["text"], context=context,
                parent_id=p.get("parent_id"),
                meta={k: p[k] for k in ("symbol", "ts_start", "ts_end") if k in p},
            ))
            if len(evidence) == top_k:
                break
        return evidence