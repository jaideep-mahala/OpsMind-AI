# ai-engine/tests/test_chunkers.py
import numpy as np

from opsmind_ai.ingestion.chunkers import chunk_document, embedding_text
from opsmind_ai.ingestion.parsers import ParsedDocument, ParsedSection


def doc_of(text, heading=None):
    return ParsedDocument([ParsedSection(text=text, heading=heading)])


def test_fixed_respects_size_and_overlaps():
    res = chunk_document(doc_of("abcdefghij" * 50), document_id="d1",
                         strategy="fixed", size=200, overlap=50)
    chunks = res.chunks
    assert len(chunks) == 3 and all(len(c.text) <= 200 for c in chunks)
    assert chunks[0].text[-50:] == chunks[1].text[:50]


def test_recursive_splits_on_paragraph_boundaries():
    text = ("Para one sentence. " * 10).strip() + "\n\n" + ("Para two sentence. " * 10).strip()
    res = chunk_document(doc_of(text), document_id="d1", strategy="recursive",
                         size=220, overlap=0)
    assert len(res.chunks) == 2
    assert res.chunks[0].text.startswith("Para one") and res.chunks[1].text.startswith("Para two")


def test_semantic_cuts_at_topic_change():
    def fake_embed(sentences):  # redis sentences -> [1,0], everything else -> [0,1]
        return np.array([[1.0, 0.0] if "redis" in s.lower() else [0.0, 1.0] for s in sentences])

    text = ("Redis is down. Redis refused connections. Redis restarted. "
            "Database pool exhausted. Database timeouts rose. Database needs tuning.")
    res = chunk_document(doc_of(text), document_id="d1", strategy="semantic",
                         embed_fn=fake_embed, min_chars=0)
    assert len(res.chunks) == 2
    assert "Redis" in res.chunks[0].text and "Database" in res.chunks[1].text


def test_parent_child_links_children_to_parents():
    text = "\n\n".join(f"Paragraph {i}. " + "word " * 60 for i in range(10))
    res = chunk_document(doc_of(text, "Guide"), document_id="d1", strategy="parent_child",
                         parent_size=1000, child_size=250, child_overlap=0)
    parents = {c.id: c for c in res.chunks if c.is_parent}
    children = [c for c in res.chunks if not c.is_parent]
    assert parents and children
    assert all(c.parent_id in parents for c in children)
    assert all(c.text in parents[c.parent_id].text for c in children)


def test_python_split_by_symbol():
    src = "import os\n\ndef a():\n    return 1\n\nclass B:\n    def m(self):\n        return 2\n"
    res = chunk_document(doc_of(src), document_id="d1", source_kind="code:python")
    headings = [c.heading for c in res.chunks]
    assert res.strategy == "structure_aware"
    assert "def a" in headings and "class B" in headings


def test_kubernetes_yaml_split_by_resource():
    y = ("kind: Deployment\nmetadata:\n  name: payment\n---\n"
         "kind: Service\nmetadata:\n  name: payment-svc\n")
    res = chunk_document(doc_of(y), document_id="d1", source_kind="code:yaml")
    assert [c.heading for c in res.chunks] == ["Deployment/payment", "Service/payment-svc"]


def test_log_keeps_stack_trace_with_its_error_and_records_time_range():
    log = ("2026-12-09T10:15:03Z ERROR payment boom\nTraceback (most recent call last):\n"
           '  File "x.py", line 1\nTimeoutError: pool\n2026-12-09T10:15:04Z INFO next event\n')
    res = chunk_document(doc_of(log), document_id="d1", source_kind="log", max_chars=150)
    assert len(res.chunks) == 2
    assert "TimeoutError" in res.chunks[0].text
    assert res.chunks[0].meta["ts_start"] == "2026-12-09T10:15:03"


def test_chunk_ids_are_deterministic():
    d = doc_of("Alpha.\n\nBeta.\n\nGamma.")
    a = chunk_document(d, document_id="d1", strategy="recursive")
    b = chunk_document(d, document_id="d1", strategy="recursive")
    other = chunk_document(d, document_id="d2", strategy="recursive")
    assert [c.id for c in a.chunks] == [c.id for c in b.chunks]
    assert a.chunks[0].id != other.chunks[0].id


def test_embedding_text_includes_source_context():
    c = chunk_document(doc_of("Raise the pool size.", "Runbook > Timeouts"),
                       document_id="d1", strategy="recursive").chunks[0]
    assert embedding_text(c, "payment.md").startswith("payment.md > Runbook > Timeouts")