import argparse
import json
import statistics
from datetime import datetime
from pathlib import Path

from opsmind_ai.evaluation import fact_recall, judge_faithfulness, load_golden
from opsmind_ai.llm import LLMError
from opsmind_ai.retrieval import build_context

from app.core.config import settings
from app.db.session import SessionLocal
from app.services import ai, rag

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--org", default="eval-auto")
    ap.add_argument("--golden", default=str(ROOT / "data/eval/golden.json"))
    ap.add_argument("--limit", type=int, help="only the first N answerable questions")
    ap.add_argument("--judge", action="store_true", help="add the faithfulness judge (2x LLM calls)")
    args = ap.parse_args()

    questions = load_golden(args.golden)
    if args.limit:
        keep = [q for q in questions if q.answerable][: args.limit]
        questions = keep + [q for q in questions if not q.answerable]

    rows = []
    with SessionLocal() as db:
        pipeline = rag.build_pipeline(db, args.org)
        for q in questions:
            try:
                a = pipeline.answer(q.question, args.org)
            except LLMError as exc:
                print(f"{q.id}: LLM error {exc}")
                rows.append({"id": q.id, "answerable": q.answerable, "error": str(exc)})
                continue
            row = {"id": q.id, "category": q.category, "answerable": q.answerable,
                   "abstained": a.abstained, "abstain_reason": a.abstain_reason,
                   "warnings": a.warnings, "cited": a.cited, "generation_ms": a.generation_ms,
                   "answer": a.answer}
            if q.answerable:
                row["fact_recall"] = 0.0 if a.abstained else fact_recall(a.answer, q.key_facts)
                row["citations_ok"] = (not a.abstained) and not a.warnings
            if args.judge and not a.abstained:
                sources, _ = build_context(a.evidence, settings.rag_max_context_chars)
                row["faithful"] = judge_faithfulness(ai.get_llm(), q.question, sources, a.answer)
            rows.append(row)
            flag = ("ABSTAIN " if a.abstained else "ANSWER  ") + f"{row.get('fact_recall', '-')}"
            print(f"{q.id:4} {flag:14} {a.generation_ms:>7} ms")

    ok = [r for r in rows if "error" not in r]
    ans = [r for r in ok if r["answerable"]]
    unans = [r for r in ok if not r["answerable"]]
    answered = [r for r in ans if not r["abstained"]]
    print("\n=== Generation summary ===")
    print(f"answerable questions:       {len(ans)}")
    print(f"  false-abstain rate:       {sum(r['abstained'] for r in ans) / max(len(ans), 1):.0%}")
    if answered:
        print(f"  key-fact recall (answered): {statistics.fmean(r['fact_recall'] for r in answered):.2f}")
        print(f"  citations valid:          {sum(r['citations_ok'] for r in answered) / len(answered):.0%}")
        print(f"  mean generation:          {statistics.fmean(r['generation_ms'] for r in answered) / 1000:.1f} s")
    judged = [r["faithful"] for r in answered if r.get("faithful") is not None]
    if judged:
        print(f"  judged faithful:          {sum(judged) / len(judged):.0%} of {len(judged)}")
    print(f"unanswerable questions:     {len(unans)}")
    print(f"  correctly abstained:      {sum(r['abstained'] for r in unans) / max(len(unans), 1):.0%}")

    print("\nQuestions to inspect:")
    for r in ans:
        if r["abstained"] or r.get("fact_recall", 1) < 1 or r.get("faithful") is False or r.get("warnings"):
            print(f"  {r['id']}: abstained={r['abstained']} recall={r.get('fact_recall')} "
                  f"faithful={r.get('faithful')} warnings={r.get('warnings')}")
    for r in unans:
        if not r["abstained"]:
            print(f"  {r['id']}: ANSWERED AN UNANSWERABLE QUESTION")

    out = ROOT / "data/eval/results" / f"generation-{datetime.now():%Y%m%d-%H%M%S}.json"
    out.write_text(json.dumps(rows, indent=2))
    print(f"\nSaved {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
