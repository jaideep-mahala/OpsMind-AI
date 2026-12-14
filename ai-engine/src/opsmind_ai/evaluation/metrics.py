import math
from collections.abc import Sequence


def matches(evidence, alternative: dict) -> bool:
    """Does this evidence come from the right file AND contain every required phrase?"""
    if evidence.filename != alternative["file"]:
        return False
    text = evidence.context.lower()
    return all(phrase.lower() in text for phrase in alternative.get("contains", []))


def groups_covered(evidence, relevant: list[list[dict]]) -> set[int]:
    return {i for i, group in enumerate(relevant)
            if any(matches(evidence, alt) for alt in group)}


def retrieval_metrics(evidence_list: Sequence, relevant: list[list[dict]],
                      ks: tuple[int, ...] = (1, 3, 5)) -> dict[str, float]:
    """Binary-relevance metrics over a best-first evidence list.

    hit@k     did any relevant evidence appear in the top k?
    recall@k  what fraction of the required groups were covered in the top k?
    mrr       1 / rank of the first relevant evidence
    ndcg@K    ranking quality; evidence only earns gain when it covers a NEW group
    """
    n_groups = max(len(relevant), 1)
    seen: set[int] = set()
    cumulative: list[int] = []
    gains: list[float] = []
    first_rank = None
    for rank, ev in enumerate(evidence_list, start=1):
        covered = groups_covered(ev, relevant)
        if covered and first_rank is None:
            first_rank = rank
        gains.append(1.0 if covered - seen else 0.0)
        seen |= covered
        cumulative.append(len(seen))

    out = {"mrr": 1.0 / first_rank if first_rank else 0.0}
    for k in ks:
        got = cumulative[min(k, len(cumulative)) - 1] if cumulative else 0
        out[f"recall@{k}"] = got / n_groups
        out[f"hit@{k}"] = 1.0 if (first_rank and first_rank <= k) else 0.0
    top = max(ks)
    dcg = sum(g / math.log2(i + 2) for i, g in enumerate(gains[:top]))
    ideal = sum(1 / math.log2(i + 2) for i in range(min(n_groups, top)))
    out[f"ndcg@{top}"] = dcg / ideal if ideal else 0.0
    return out


def gate_signal(evidence_list: Sequence) -> float:
    """The number the abstention gate looks at: best rerank probability if the reranker
    ran, otherwise best dense cosine."""
    if not evidence_list:
        return 0.0
    reranked = [e.rerank_score for e in evidence_list if e.rerank_score is not None]
    if reranked:
        return max(reranked)
    return max(e.dense_score if e.dense_score is not None else e.score for e in evidence_list)


def sweep_threshold(answerable: list[float], unanswerable: list[float],
                    thresholds: Sequence[float]) -> list[tuple[float, float, float]]:
    """For each threshold: (threshold, false_abstain_rate, false_answer_rate)."""
    rows = []
    for t in thresholds:
        false_abstain = sum(s < t for s in answerable) / max(len(answerable), 1)
        false_answer = sum(s >= t for s in unanswerable) / max(len(unanswerable), 1)
        rows.append((t, false_abstain, false_answer))
    return rows
