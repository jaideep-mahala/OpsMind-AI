# scripts/search_debug.py
import sys

from app.services.ai import get_embedder, get_vector_store

query = " ".join(sys.argv[1:]) or "why is the payment service returning 503"
embedder, store = get_embedder(), get_vector_store()
for hit in store.search(embedder.embed_query(query), org_id="default", limit=5):
    p = hit.payload
    print(f"{hit.score:.3f} | {p['filename']} | {p.get('heading')}")
    print(f"        {p['text'][:150]!r}")