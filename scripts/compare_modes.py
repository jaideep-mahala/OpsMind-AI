import sys

from app.db.session import SessionLocal
from app.services import rag

QUERIES = sys.argv[1:] or [
    "why is the payment service returning 503",
    "database connection limit reached",
    "ERR_CONNECTION_REFUSED",
    "QueuePool limit of size 5 overflow 10 reached",
    "INC-001",
]
CONFIGS = [("dense", False), ("sparse", False), ("hybrid", False), ("hybrid", True)]

with SessionLocal() as db:
    retriever = rag.build_retriever(db, "default")
    for q in QUERIES:
        print(f"\n=== {q}")
        for mode, rerank in CONFIGS:
            print(f"  [{mode}{'+rerank' if rerank else ''}]")
            for e in retriever.retrieve(q, "default", top_k=3, mode=mode, rerank=rerank):
                print(f"     {e.filename} | {e.heading} | score={e.score:.3f}")
