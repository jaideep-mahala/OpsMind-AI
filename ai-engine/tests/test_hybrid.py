from opsmind_ai.embeddings.sparse import SparseEncoder, tokenize
from opsmind_ai.rag import RagPipeline
from opsmind_ai.retrieval import Evidence, Retriever, rrf_scores
from opsmind_ai.vectorstore import SearchHit
from test_rag import FakeEmbedder, FakeLLM, StubRetriever   # reuse Stage 3 fakes


# ---------- sparse encoder ----------
def test_identifiers_kept_whole_and_split():
    tokens = tokenize("ERR_CONNECTION_REFUSED to redis:6379")
    assert {"err_connection_refused", "refused", "redis", "6379"} <= set(tokens)
    assert "the" not in tokenize("the redis")


def test_camel_case_split_and_whole():
    assert {"queuepool", "queue", "pool"} <= set(tokenize("QueuePool"))


def test_query_terms_line_up_with_document_terms():
    enc = SparseEncoder()
    d_idx, _ = enc.encode_document("pool exhausted: ERR_CONNECTION_REFUSED on redis")
    q_idx, _ = enc.encode_query("err_connection_refused")
    assert set(q_idx) <= set(d_idx)


def test_term_frequency_saturates():
    enc = SparseEncoder()
    _, one = enc.encode_document("pool")
    _, three = enc.encode_document("pool pool pool")
    assert one[0] < three[0] < 3 * one[0]


# ---------- RRF ----------
def test_rrf_rewards_agreement_between_lists():
    s = rrf_scores([["a", "b", "c"], ["c", "a", "d"]], k=60)
    assert sorted(s, key=s.get, reverse=True) == ["a", "c", "b", "d"]


# ---------- hybrid retriever ----------
def sh(cid, text, score):
    return SearchHit(id=cid, score=score, payload={
        "chunk_id": cid, "document_id": "d", "filename": "f.md", "doc_type": "runbook",
        "heading": "H", "page": None, "parent_id": None, "text": text})


class HybridStore:
    def search(self, vector, org_id, limit=5, **kw):
        return [sh("d1", "other text", 0.80), sh("d2", "shared pool text", 0.60)]

    def search_sparse(self, sparse, org_id, limit=5, **kw):
        return [sh("s1", "ERR_CONNECTION_REFUSED pool exhausted", 12.0),
                sh("d2", "shared pool text", 9.0)]

    def dense_scores(self, ids, vector):
        return {i: 0.2 for i in ids}


class FakeSparse:
    def encode_query(self, q):
        return ([1], [1.0])


class FakeReranker:
    def score(self, query, passages):
        return [0.9 if "ERR_CONNECTION_REFUSED" in p else 0.01 for p in passages]


def make(reranker=None, mode="hybrid"):
    return Retriever(FakeEmbedder(), HybridStore(), sparse_encoder=FakeSparse(),
                     reranker=reranker, mode=mode)


def test_hybrid_ranks_docs_found_by_both_lists_first_and_fills_dense_score():
    ev = make().retrieve("q", "org", rerank=False)
    assert ev[0].chunk_id == "d2"                      # in both lists
    s1 = next(e for e in ev if e.chunk_id == "s1")     # found only by BM25
    assert s1.dense_score == 0.2 and s1.sparse_score == 12.0


def test_reranker_can_reorder_and_scores_are_exposed():
    ev = make(FakeReranker()).retrieve("q", "org")
    assert ev[0].chunk_id == "s1" and ev[0].rerank_score == 0.9


def test_rerank_requested_without_reranker_is_an_error():
    import pytest
    with pytest.raises(ValueError):
        make().retrieve("q", "org", rerank=True)


# ---------- gate ----------
def ev(score, dense=None, rerank=None):
    return Evidence(n=1, chunk_id="c", document_id="d", filename="f", doc_type="runbook",
                    heading=None, page=None, score=score, matched_text="m", context="c",
                    dense_score=dense, rerank_score=rerank)


def test_reranker_can_veto_a_high_cosine_match():
    llm = FakeLLM("never")
    result = RagPipeline(StubRetriever([ev(0.01, dense=0.8, rerank=0.01)]), llm).answer("q", "org")
    assert result.abstain_reason == "low_retrieval_score" and llm.calls == 0


def test_strong_rerank_passes_even_with_low_cosine():
    llm = FakeLLM("Cause is pool [1].")
    result = RagPipeline(StubRetriever([ev(0.9, dense=0.2, rerank=0.9)]), llm).answer("q", "org")
    assert not result.abstained and llm.calls == 1
