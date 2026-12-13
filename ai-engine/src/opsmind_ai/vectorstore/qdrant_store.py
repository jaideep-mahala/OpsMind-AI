from dataclasses import dataclass
from datetime import datetime

import numpy as np
from qdrant_client import QdrantClient, models

DENSE, SPARSE = "dense", "bm25"
TimeWindow = tuple[datetime | None, datetime | None]


@dataclass
class SearchHit:
    id: str
    score: float
    payload: dict


def _filter(org_id: str, document_id=None, doc_types=None,
            time_window: TimeWindow | None = None) -> models.Filter:
    must: list = [models.FieldCondition(key="org_id", match=models.MatchValue(value=org_id))]
    if document_id:
        must.append(models.FieldCondition(key="document_id",
                                          match=models.MatchValue(value=str(document_id))))
    if doc_types:
        must.append(models.FieldCondition(key="doc_type",
                                          match=models.MatchAny(any=list(doc_types))))
    if time_window and any(time_window):
        start, end = time_window
        overlap = []
        if end:      # chunk started before the window ended
            overlap.append(models.FieldCondition(key="ts_start", range=models.DatetimeRange(lte=end)))
        if start:    # chunk ended after the window started
            overlap.append(models.FieldCondition(key="ts_end", range=models.DatetimeRange(gte=start)))
        must.append(models.Filter(should=[
            models.Filter(must=overlap),
            # chunks without timestamps (runbooks, configs) are never excluded by a time window
            models.IsEmptyCondition(is_empty=models.PayloadField(key="ts_start")),
        ]))
    return models.Filter(must=must)


class VectorStore:
    def __init__(self, url: str, collection: str, dim: int):
        self.client = QdrantClient(url=url, timeout=30)
        self.collection = collection
        self.dim = dim

    def ensure_collection(self) -> None:
        if not self.client.collection_exists(self.collection):
            self.client.create_collection(
                self.collection,
                vectors_config={DENSE: models.VectorParams(size=self.dim,
                                                           distance=models.Distance.COSINE)},
                # IDF modifier: Qdrant computes IDF from the collection, we supply the TF part
                sparse_vectors_config={SPARSE: models.SparseVectorParams(
                    modifier=models.Modifier.IDF)},
            )
            self.client.create_payload_index(
                self.collection, "org_id",
                models.KeywordIndexParams(type=models.KeywordIndexType.KEYWORD, is_tenant=True),
            )
            for field in ("document_id", "doc_type", "strategy"):
                self.client.create_payload_index(self.collection, field,
                                                 models.PayloadSchemaType.KEYWORD)
            for field in ("ts_start", "ts_end"):
                self.client.create_payload_index(self.collection, field,
                                                 models.PayloadSchemaType.DATETIME)
            return
        vectors = self.client.get_collection(self.collection).config.params.vectors
        if not isinstance(vectors, dict) or DENSE not in vectors:
            raise RuntimeError(f"Collection '{self.collection}' uses the old unnamed-vector schema.")
        if vectors[DENSE].size != self.dim:
            raise RuntimeError(
                f"Collection '{self.collection}' has dim {vectors[DENSE].size}, "
                f"model produces {self.dim}. Use a different collection per embedding model."
            )

    def upsert(self, points: list[tuple[str, list[float], tuple[list[int], list[float]], dict]],
               batch_size: int = 128) -> None:
        """points: (id, dense_vector, (sparse_indices, sparse_values), payload)"""
        for i in range(0, len(points), batch_size):
            structs = []
            for pid, dense, (idx, val), payload in points[i:i + batch_size]:
                vector = {DENSE: dense}
                if idx:
                    vector[SPARSE] = models.SparseVector(indices=idx, values=val)
                structs.append(models.PointStruct(id=pid, vector=vector, payload=payload))
            self.client.upsert(self.collection, points=structs, wait=True)

    def delete_document(self, org_id: str, document_id) -> None:
        self.client.delete(
            self.collection,
            points_selector=models.FilterSelector(filter=_filter(org_id, document_id)),
            wait=True,
        )

    def count_document(self, org_id: str, document_id) -> int:
        return self.client.count(self.collection,
                                 count_filter=_filter(org_id, document_id), exact=True).count

    @staticmethod
    def _hits(result) -> list[SearchHit]:
        return [SearchHit(id=str(p.id), score=p.score, payload=p.payload or {})
                for p in result.points]

    def search(self, vector, org_id: str, limit: int = 5, doc_types=None,
               time_window: TimeWindow | None = None) -> list[SearchHit]:
        """Dense (semantic) search."""
        return self._hits(self.client.query_points(
            self.collection, query=[float(x) for x in vector], using=DENSE,
            query_filter=_filter(org_id, doc_types=doc_types, time_window=time_window),
            limit=limit, with_payload=True,
        ))

    def search_sparse(self, sparse: tuple[list[int], list[float]], org_id: str, limit: int = 5,
                      doc_types=None, time_window: TimeWindow | None = None) -> list[SearchHit]:
        """BM25 (exact-term) search."""
        indices, values = sparse
        if not indices:
            return []
        return self._hits(self.client.query_points(
            self.collection, query=models.SparseVector(indices=indices, values=values),
            using=SPARSE,
            query_filter=_filter(org_id, doc_types=doc_types, time_window=time_window),
            limit=limit, with_payload=True,
        ))

    def dense_scores(self, ids: list[str], vector) -> dict[str, float]:
        """Cosine similarity for specific points (used for hits that only BM25 found).
        Vectors are L2-normalised, so cosine == dot product. IDs come from tenant-filtered hits."""
        records = self.client.retrieve(self.collection, ids=ids, with_vectors=[DENSE],
                                       with_payload=False)
        q = np.asarray(vector, dtype=float)
        return {str(r.id): float(np.dot(q, np.asarray(r.vector[DENSE]))) for r in records}
