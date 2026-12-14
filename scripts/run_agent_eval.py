import argparse
import json
import time
from datetime import datetime
from pathlib import Path

from opsmind_ai.agents import InvestigationAgent, MeteredLLM, ToolBox, parse_time_window
from opsmind_ai.llm import LLMError

from app.core.config import settings
from app.db.session import SessionLocal
from app.services import ai, rag

ROOT = Path(__file__).resolve().parents[1]
CONF_RANK = {"low": 0, "medium": 1, "high": 2}


def load_scenarios(path: str) -> list[dict]:
    return json.loads(Path(path).read_text())


def first_hit(text: str, words: list[str]) -> str | None:
    text = (text or "").lower()
    return next((w for w in words if w.lower() in text), None)


def confidence_ok(conf: str, cap: str) -> bool:
    return CONF_RANK.get(conf, 0) <= CONF_RANK.get(cap, 2)


def run_agent(db, org: str, alert: dict) -> dict:
    toolbox = ToolBox(rag.build_retriever(db, org), org, time_window=parse_time_window(alert),
                      min_score=settings.agent_min_score,
                      triage_min_score=settings.agent_triage_min_score,
                      min_rerank_score=settings.rag_min_rerank_score,
                      max_calls=settings.agent_max_tool_calls)
    llm = MeteredLLM(ai.get_llm())
    agent = InvestigationAgent(llm, toolbox, max_iterations=settings.agent_max_iterations,
                               max_seconds=settings.agent_max_seconds)
    start = time.perf_counter()
    final = agent.run(alert)
    elapsed = time.perf_counter() - start

    report = final["report"]
    files = sorted({e["filename"] for e in report["evidence"].values()})
    return {
        "status": final.get("status", "completed"),
        "undetermined": bool(report["undetermined"]),
        "root_cause": report["root_cause"]["statement"],
        "confidence": report["root_cause"]["confidence"],
        "stop_reason": report["stop_reason"],
        "warnings": report["warnings"],
        "summary": report["summary"],
        "evidence_files": files,
        "hypotheses": len(final.get("hypotheses", [])),
        "hypotheses_detail": [{"id": h["id"], "status": h["status"], "supporting": h["supporting"],
                               "statement": h["statement"]} for h in final.get("hypotheses", [])],
        "trace": [{"node": e.get("node"), "tool": e.get("tool"), "query": e.get("query"),
                   "found": e.get("found")} for e in final.get("trace", [])
                  if e.get("node") in ("triage", "investigate")],
        "trace_len": len(final.get("trace", [])),
        "seconds": round(elapsed, 1),
        "llm_calls": llm.calls,
        "tool_calls": toolbox.calls,
        "prompt_tokens": llm.prompt_tokens,
        "completion_tokens": llm.completion_tokens,
    }


def judge(agent: dict, expect: dict) -> dict:
    keyword = first_hit(f"{agent['root_cause'] or ''} {agent['summary']}", expect["root_cause_any"])
    evidence_hit = (not expect["evidence_any"]) or bool(set(expect["evidence_any"]) & set(agent["evidence_files"]))
    cap_ok = confidence_ok(agent["confidence"], expect["max_confidence"])
    if expect["undetermined"]:
        resolved = agent["undetermined"]
    else:
        resolved = (not agent["undetermined"]) and keyword is not None and cap_ok
    return {
        "keyword_hit": keyword,
        "evidence_hit": evidence_hit,
        "confidence_ok": cap_ok,
        "resolved": resolved,
        "invented_cause": expect["undetermined"] and not agent["undetermined"],
    }


def run_rag(db, org: str, question: str, expect: dict) -> dict:
    pipeline = rag.build_pipeline(db, org)
    start = time.perf_counter()
    answer = pipeline.answer(question, org)
    elapsed = time.perf_counter() - start
    keyword = None if answer.abstained else first_hit(answer.answer, expect["root_cause_any"])
    if expect["undetermined"]:
        resolved = answer.abstained
    else:
        resolved = (not answer.abstained) and keyword is not None
    return {
        "abstained": answer.abstained,
        "abstain_reason": answer.abstain_reason,
        "answer": answer.answer,
        "keyword_hit": keyword,
        "resolved": resolved,
        "seconds": round(elapsed, 1),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--org", default="eval-agent")
    ap.add_argument("--scenarios", default=str(ROOT / "data/eval/scenarios.json"))
    ap.add_argument("--only", nargs="+", help="run only these scenario ids")
    ap.add_argument("--no-rag", action="store_true", help="skip the RAG baseline comparison")
    args = ap.parse_args()

    scenarios = load_scenarios(args.scenarios)
    if args.only:
        wanted = set(args.only)
        scenarios = [s for s in scenarios if s["id"] in wanted]
        missing = wanted - {s["id"] for s in scenarios}
        if missing:
            raise SystemExit(f"unknown scenario ids: {sorted(missing)}")

    rows = []
    with SessionLocal() as db:
        for sc in scenarios:
            print(f"\n[{sc['id']}] running investigation ...", flush=True)
            t0 = time.perf_counter()
            try:
                agent = run_agent(db, args.org, sc["alert"])
                verdict = judge(agent, sc["expect"])
            except LLMError as exc:
                agent = {"status": "failed", "error": str(exc),
                         "seconds": round(time.perf_counter() - t0, 1), "llm_calls": 0,
                         "tool_calls": 0, "undetermined": None, "confidence": None,
                         "root_cause": None, "summary": "", "evidence_files": [], "stop_reason": None,
                         "warnings": [], "hypotheses": 0, "hypotheses_detail": [], "trace": [],
                         "trace_len": 0, "prompt_tokens": 0, "completion_tokens": 0}
                verdict = {"resolved": False, "invented_cause": False, "keyword_hit": None,
                           "evidence_hit": False, "confidence_ok": False}
            outcome = ("ERROR " + agent["error"]) if agent.get("error") else (
                "UNDETERMINED" if agent["undetermined"] else (agent["root_cause"] or ""))
            print(f"[{sc['id']}] agent: {outcome}"
                  f" (confidence={agent['confidence']}, {agent['seconds']}s, {agent['llm_calls']} LLM calls,"
                  f" {agent['tool_calls']} tools) resolved={verdict['resolved']}", flush=True)
            rag_row = None
            if not args.no_rag:
                try:
                    rag_row = run_rag(db, args.org, sc["rag_question"], sc["expect"])
                    print(f"[{sc['id']}] RAG: {'ABSTAIN' if rag_row['abstained'] else 'ANSWER'}"
                          f" ({rag_row['seconds']}s) resolved={rag_row['resolved']}", flush=True)
                except LLMError as exc:
                    rag_row = {"error": str(exc), "resolved": False, "abstained": None,
                               "keyword_hit": None, "seconds": 0}
                    print(f"[{sc['id']}] RAG: LLM error {exc}", flush=True)
            rows.append({"scenario": sc["id"], "expect": sc["expect"], "agent": agent,
                         "verdict": verdict, "rag": rag_row})

    # ---- summary
    print(f"\n=== Agent vs RAG ({args.org}, {ai.get_llm().model}) ===")
    print(f"{'scenario':18}{'agent':22}{'conf':8}{'evid':6}{'invent':8}{'sec':>7}{'llm':>5}{'tool':>5}"
          f"  | {'RAG':10}{'hit':5}{'sec':>6}")
    for row in rows:
        a, v, r = row["agent"], row["verdict"], row["rag"] or {}
        outcome = "resolved" if v["resolved"] else ("undetermined" if a["undetermined"] else "unresolved")
        print(f"{row['scenario']:18}{outcome:22}{str(a['confidence']):8}{str(v['evidence_hit']):6}"
              f"{str(v['invented_cause']):8}{a['seconds']:>7}{a['llm_calls']:>5}{a['tool_calls']:>5}"
              f"  | {'ABSTAIN' if r.get('abstained') else 'ANSWER':10}{str(r.get('keyword_hit')):5}"
              f"{r.get('seconds', 0):>6}")

    resolved = sum(r["verdict"]["resolved"] for r in rows)
    invented = sum(r["verdict"]["invented_cause"] for r in rows)
    unknowns = sum(1 for r in rows if r["expect"]["undetermined"])
    rag_rows = [r["rag"] for r in rows if r["rag"] is not None]
    rag_resolved = sum(bool(r.get("resolved")) for r in rag_rows)
    print(f"\nAgent resolved {resolved}/{len(rows)}; invented causes {invented}/{max(unknowns, 1)} unknowns;"
          f" mean {sum(r['agent']['seconds'] for r in rows) / max(len(rows), 1):.0f}s,"
          f" {sum(r['agent']['llm_calls'] for r in rows)} LLM calls,"
          f" {sum(r['agent']['tool_calls'] for r in rows)} tool calls")
    if rag_rows:
        print(f"RAG baseline resolved {rag_resolved}/{len(rag_rows)}")

    out = ROOT / "data" / "eval" / "results" / f"agent-eval-{datetime.now().strftime('%Y%m%d-%H%M%S')}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"org": args.org, "model": ai.get_llm().model, "rows": rows}, indent=2))
    print(f"\nWrote {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
