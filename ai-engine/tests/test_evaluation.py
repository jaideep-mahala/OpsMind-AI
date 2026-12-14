from opsmind_ai.evaluation import fact_recall, gate_signal, retrieval_metrics, sweep_threshold
from opsmind_ai.retrieval import Evidence


def ev(filename, context, rerank=None, dense=None, score=0.5):
    return Evidence(n=1, chunk_id="c", document_id="d", filename=filename, doc_type="runbook",
                    heading=None, page=None, score=score, matched_text=context, context=context,
                    dense_score=dense, rerank_score=rerank)


TWO_GROUPS = [[{"file": "a.md", "contains": ["pool"]}], [{"file": "b.md", "contains": ["ttl"]}]]


def test_mrr_and_hits_use_rank_of_first_relevant():
    m = retrieval_metrics([ev("x.md", "nothing"), ev("a.md", "Connection POOL exhausted")], TWO_GROUPS)
    assert m["mrr"] == 0.5 and m["hit@1"] == 0.0 and m["hit@3"] == 1.0
    assert m["recall@3"] == 0.5          # only one of two required groups covered


def test_covering_all_groups_gives_perfect_scores():
    m = retrieval_metrics([ev("a.md", "pool"), ev("b.md", "TTL missing")], TWO_GROUPS)
    assert m["recall@3"] == 1.0 and m["ndcg@5"] == 1.0 and m["mrr"] == 1.0


def test_alternatives_are_any_of():
    rel = [[{"file": "a.md", "contains": ["x"]}, {"file": "b.md", "contains": ["x"]}]]
    assert retrieval_metrics([ev("b.md", "has x")], rel)["hit@1"] == 1.0


def test_all_phrases_must_appear_and_file_must_match():
    rel = [[{"file": "a.md", "contains": ["one", "two"]}]]
    assert retrieval_metrics([ev("a.md", "only one")], rel)["hit@5"] == 0.0
    assert retrieval_metrics([ev("other.md", "one two")], rel)["hit@5"] == 0.0


def test_duplicate_evidence_does_not_inflate_ndcg():
    rel = [[{"file": "a.md", "contains": ["pool"]}]]
    m = retrieval_metrics([ev("a.md", "pool"), ev("a.md", "pool again")], rel)
    assert m["ndcg@5"] == 1.0 and m["recall@5"] == 1.0


def test_empty_results_score_zero():
    m = retrieval_metrics([], TWO_GROUPS)
    assert m["mrr"] == 0.0 and m["recall@5"] == 0.0 and m["ndcg@5"] == 0.0


def test_gate_signal_prefers_rerank_over_cosine():
    assert gate_signal([ev("a", "t", rerank=0.9, dense=0.1), ev("b", "t", rerank=0.2, dense=0.9)]) == 0.9
    assert gate_signal([ev("a", "t", dense=0.6, score=0.01)]) == 0.6
    assert gate_signal([]) == 0.0


def test_threshold_sweep():
    rows = sweep_threshold([0.9, 0.6, 0.2], [0.1, 0.4], [0.3, 0.5])
    assert rows[0] == (0.3, 1 / 3, 0.5)      # 0.2 wrongly abstains; 0.4 wrongly answers
    assert rows[1] == (0.5, 1 / 3, 0.0)


def test_fact_recall():
    assert fact_recall("Set DB_POOL_SIZE to 20", ["db_pool_size", "20", "ttl"]) == 2 / 3
    assert fact_recall("anything", []) == 1.0
