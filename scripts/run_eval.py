import argparse
import json
import statistics
import time
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from opsmind_ai.evaluation import gate_signal, load_golden, retrieval_metrics, sweep_threshold

from app.core.config import settings
from app.db.session import SessionLocal
from app.services import ai, rag

ROOT = Path(__file__).resolve().parents[1]
ALL_CONFIGS = ["dense", "sparse", "hybrid", "hybrid+rerank"]
SHOWN = ["hit@1", "recall@3", "recall@5", "mrr", "ndcg@5"]
THRESHOLDS = [0.01, 0.02, 0.05, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7]


def parse_config(label: str) -> tuple[str, bool]:
    mode, _, rerank = label.partition("+")
    return mode, rerank == "rerank"


def mean(rows: list[dict], key: str) -> float:
    return statistics.fmean(r["metrics"][key] for r in rows) if rows else 0.0


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--orgs", nargs="+", default=["eval-auto"])
    ap.add_argument("--configs", nargs="+", default=ALL_CONFIGS)
    ap.add_argument("--golden", default=str(ROOT / "data/eval/golden.json"))
    ap.add_argument("--k", type=int, default=10)
    ap.add_argument("--sweep", action="store_true", help="print abstention threshold sweep")
    args = ap.parse_args()

    questions = load_golden(args.golden)
    has_reranker = ai.get_reranker() is not None
    configs = [c for c in args.configs if has_reranker or not c.endswith("+rerank")]
    results: dict[str, dict] = {}

    with SessionLocal() as db:
        for org in args.orgs:
            retriever = rag.build_retriever(db, org)
            for label in configs:
                mode, rerank = parse_config(label)
                retriever.retrieve("warm up", org, top_k=1, mode=mode, rerank=rerank)  # load models
                rows = []
                for q in questions:
                    start = time.perf_counter()
                    evidence = retriever.retrieve(q.question, org, top_k=args.k,
                                                  candidate_k=settings.rag_candidate_k,
                                                  mode=mode, rerank=rerank)
                    row = {"id": q.id, "category": q.category, "answerable": q.answerable,
                           "latency_ms": (time.perf_counter() - start) * 1000,
                           "signal": gate_signal(evidence),
                           "top": [f"{e.filename} | {e.heading}" for e in evidence[:3]]}
                    if q.answerable:
                        row["metrics"] = retrieval_metrics(evidence, q.relevant)
                    rows.append(row)
                results[f"{org} / {label}"] = {"rows": rows}

    # ---- summary table
    ans = lambda rows: [r for r in rows if r["answerable"]]          # noqa: E731
    print(f"\n{'org / config':34}" + "".join(f"{m:>10}" for m in SHOWN) + f"{'p50 ms':>9}")
    for name, res in results.items():
        a = ans(res["rows"])
        p50 = statistics.median(r["latency_ms"] for r in res["rows"])
        print(f"{name:34}" + "".join(f"{mean(a, m):>10.3f}" for m in SHOWN) + f"{p50:>9.0f}")

    # ---- per-category MRR
    categories = sorted({q.category for q in questions if q.answerable})
    print(f"\nMRR by category ({len(ans(next(iter(results.values()))['rows']))} answerable questions)")
    print(f"{'org / config':34}" + "".join(f"{c[:11]:>12}" for c in categories))
    for name, res in results.items():
        by_cat = defaultdict(list)
        for r in ans(res["rows"]):
            by_cat[r["category"]].append(r)
        print(f"{name:34}" + "".join(f"{mean(by_cat[c], 'mrr'):>12.2f}" for c in categories))

    # ---- failures of the last configuration
    last_name, last = list(results.items())[-1]
    print(f"\nQuestions with no relevant result in the top 5 [{last_name}]")
    for r in ans(last["rows"]):
        if r["metrics"]["hit@5"] == 0:
            print(f"  {r['id']} ({r['category']}): " + " || ".join(r["top"]))

    # ---- abstention threshold sweep
    if args.sweep:
        for name, res in results.items():
            a_sig = [r["signal"] for r in res["rows"] if r["answerable"]]
            u_sig = [r["signal"] for r in res["rows"] if not r["answerable"]]
            print(f"\nGate sweep [{name}]  answerable signals: min={min(a_sig):.2f} "
                  f"median={statistics.median(a_sig):.2f}   unanswerable: max={max(u_sig):.2f}")
            print("  threshold  false_abstain  false_answer")
            for t, fa, fans in sweep_threshold(a_sig, u_sig, THRESHOLDS):
                print(f"  {t:>9.2f}  {fa:>13.0%}  {fans:>12.0%}")

    out = ROOT / "data/eval/results" / f"retrieval-{datetime.now():%Y%m%d-%H%M%S}.json"
    out.write_text(json.dumps(results, indent=2))
    print(f"\nSaved {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
