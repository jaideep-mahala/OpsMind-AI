import sys
import time
import uuid

import httpx

API = "http://localhost:8000/api/v1"
failures = 0


def check(ok: bool, label: str) -> None:
    global failures
    failures += 0 if ok else 1
    print(("PASS  " if ok else "FAIL  ") + label)


def signup(name: str) -> httpx.Client:
    c = httpx.Client(base_url=API, timeout=60)
    email = f"{name}-{uuid.uuid4().hex[:8]}@example.com"
    r = c.post("/auth/signup", json={"org_name": f"Org {name}", "email": email, "password": "correct-horse-battery"})
    assert r.status_code == 201, r.text
    c.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
    c.email = email
    return c


a, b = signup("A"), signup("B")
marker = f"VAULT-{uuid.uuid4().hex[:10]}"

check(httpx.get(f"{API}/knowledge/documents").status_code == 401, "unauthenticated request is rejected (401)")

r = a.post("/documents/upload", files={"file": ("a-secret.md", f"# Secret\nThe vault code is {marker}.", "text/markdown")},
           data={"doc_type": "runbook"})
check(r.status_code == 201, "A uploads a document")
doc_id = r.json()["document"]["id"]
a.post("/knowledge/ingest", json={"document_id": doc_id, "strategy": "auto"})

indexed = False
for _ in range(90):
    if a.get(f"/knowledge/documents/{doc_id}").json()["status"] == "indexed":
        indexed = True
        break
    time.sleep(2)
check(indexed, "A's document gets indexed (needs `make worker` running)")

check(b.get("/knowledge/documents").json() == [], "B's document list is empty")
for path in ("", "/parsed", "/chunks", "/raw"):
    check(b.get(f"/knowledge/documents/{doc_id}{path}").status_code == 404, f"B gets 404 for A's document{path or ''}")
check(b.post("/knowledge/ingest", json={"document_id": doc_id}).status_code == 404, "B cannot re-index A's document")
check(b.delete(f"/knowledge/documents/{doc_id}").status_code == 404, "B cannot delete A's document")

if indexed:
    mine = a.post("/retrieval/search", json={"query": marker, "top_k": 3}).json()
    theirs = b.post("/retrieval/search", json={"query": marker, "top_k": 3}).json()
    check(any(marker in e["matched_text"] for e in mine), "A finds its own content via search")
    check(not any(marker in e["matched_text"] + e["context"] for e in theirs), "B's search never returns A's content")
    reply = b.post("/chat", json={"question": f"What is the vault code {marker}?"}).json()
    check(marker not in reply["answer"] and not reply["sources"], "B's chat never sees A's content")

viewer_email = f"viewer-{uuid.uuid4().hex[:8]}@example.com"
check(a.post("/admin/users", json={"email": viewer_email, "password": "correct-horse-battery", "role": "viewer"}).status_code == 201,
      "A's admin creates a viewer")
v = httpx.Client(base_url=API, timeout=60)
token = v.post("/auth/login", json={"email": viewer_email, "password": "correct-horse-battery"}).json()["access_token"]
v.headers["Authorization"] = f"Bearer {token}"
check(v.post("/documents/upload", files={"file": ("x.md", "# x\ny", "text/markdown")}).status_code == 403, "viewer cannot upload (403)")
check(v.get("/knowledge/documents").status_code == 200, "viewer can read documents")
check(v.get("/admin/users").status_code == 403, "viewer cannot list users (403)")
check(b.get("/admin/users").status_code == 200 and len(b.get("/admin/users").json()) == 1, "B's admin sees only B's users")

check(a.delete(f"/knowledge/documents/{doc_id}").status_code == 204, "A (admin) deletes the document")
if indexed:
    after = a.post("/retrieval/search", json={"query": marker, "top_k": 3}).json()
    check(not any(marker in e["matched_text"] for e in after), "deleted content is gone from the vector index")

print(f"\n{failures} failure(s)")
sys.exit(1 if failures else 0)
