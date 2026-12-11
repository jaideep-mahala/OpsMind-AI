# ai-engine/src/opsmind_ai/vectorstore/qdrant_store.py
from dataclasses import dataclass

from qdrant_client import QdrantClient, models


@dataclass
class SearchHit:
    id: str
    score: float
    payload: dict


def _filter(org_id: str, document_id=None, doc_types=None) -> models.Filter:
    must = [models.FieldCondition(key="org_id", match=models.MatchValue(value=org_id))]
    if document_id:
        must.append(models.FieldCondition(key="document_id",
                                          match=models.MatchValue(value=str(document_id))))
    if doc_types:
        must.append(models.FieldCondition(key="doc_type",
                                          match=models.MatchAny(any=list(doc_types))))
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
                vectors_config=models.VectorParams(size=self.dim, distance=models.Distance.COSINE),
            )
            # org_id is the tenant key: Qdrant co-locates each tenant's vectors for fast filtering
            self.client.create_payload_index(
                self.collection, "org_id",
                models.KeywordIndexParams(type=models.KeywordIndexType.KEYWORD, is_tenant=True),
            )
            for field in ("document_id", "doc_type", "strategy"):
                self.client.create_payload_index(self.collection, field,
                                                 models.PayloadSchemaType.KEYWORD)
            return
        existing = self.client.get_collection(self.collection).config.params.vectors.size
        if existing != self.dim:
            raise RuntimeError(
                f"Collection '{self.collection}' has dim {existing}, model produces {self.dim}. "
                "Use a different collection for a different embedding model."
            )

    def upsert(self, points: list[tuple[str, list[float], dict]], batch_size: int = 128) -> None:
        for i in range(0, len(points), batch_size):
            batch = points[i:i + batch_size]
            self.client.upsert(
                self.collection,
                points=[models.PointStruct(id=pid, vector=vec, payload=payload)
                        for pid, vec, payload in batch],
                wait=True,
            )

    def delete_document(self, org_id: str, document_id) -> None:
        self.client.delete(
            self.collection,
            points_selector=models.FilterSelector(filter=_filter(org_id, document_id)),
            wait=True,
        )

    def count_document(self, org_id: str, document_id) -> int:
        return self.client.count(self.collection,
                                 count_filter=_filter(org_id, document_id), exact=True).count

    def search(self, vector, org_id: str, limit: int = 5, doc_types=None) -> list[SearchHit]:
        result = self.client.query_points(
            self.collection,
            query=[float(x) for x in vector],
            query_filter=_filter(org_id, doc_types=doc_types),
            limit=limit,
            with_payload=True,
        )
        return [SearchHit(id=str(p.id), score=p.score, payload=p.payload or {})
                for p in result.points]