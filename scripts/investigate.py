import argparse
import json

from opsmind_ai.agents import InvestigationAgent, MeteredLLM, ToolBox, parse_time_window

from app.core.config import settings
from app.db.session import SessionLocal
from app.services import ai, rag


def show(event: dict) -> None:
    node = event["node"]
    if node in ("triage", "investigate"):
        print(f"  [{event['t']:>6}s] {node:11} {event['tool']}({event['query']!r}) -> {event['found']}")
    elif node == "hypothesize":
        for h in event["hypotheses"]:
            print(f"  [{event['t']:>6}s] hypothesis {h['id']}: {h['statement']}")
    elif node == "evaluate":
        print(f"  [{event['t']:>6}s] evaluate    " + ", ".join(f"{r['id']}={r['status']}" for r in event["results"]))
    else:
        print(f"  [{event['t']:>6}s] {node}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--org", default="default")
    ap.add_argument("--title", required=True)
    ap.add_argument("--description", default="")
    ap.add_argument("--time-from")
    ap.add_argument("--time-to")
    args = ap.parse_args()
    alert = {"title": args.title, "description": args.description,
             "time_from": args.time_from, "time_to": args.time_to}

    seen = 0
    with SessionLocal() as db:
        retriever = rag.build_retriever(db, args.org)
        toolbox = ToolBox(retriever, args.org, time_window=parse_time_window(alert),
                          min_score=settings.agent_min_score,
                          triage_min_score=settings.agent_triage_min_score,
                          min_rerank_score=settings.rag_min_rerank_score,
                          max_calls=settings.agent_max_tool_calls)
        llm = MeteredLLM(ai.get_llm())
        agent = InvestigationAgent(llm, toolbox, max_iterations=settings.agent_max_iterations,
                                   max_seconds=settings.agent_max_seconds)

        def on_step(state):
            nonlocal seen
            for event in state.get("trace", [])[seen:]:
                show(event)
            seen = len(state.get("trace", []))

        final = agent.run(alert, on_step)

    r = final["report"]
    print(f"\n=== {'UNDETERMINED' if r['undetermined'] else 'ROOT CAUSE'}"
          f" (confidence: {r['root_cause']['confidence']}, stopped: {r['stop_reason']}) ===")
    print(r["root_cause"]["statement"] or "No supported hypothesis.")
    print(f"\nSummary: {r['summary']}\n\nRecommended actions (all require human approval):")
    for a in r["recommended_actions"]:
        print(f"  {a['index']}. [{a['risk']:6}] {a['description']}  {a['evidence_ids']}")
    print("\nEvidence cited:")
    for eid, e in r["evidence"].items():
        print(f"  {eid} {e['filename']} | {e['heading']}")
    print(f"\nwarnings={r['warnings']}  llm_calls={llm.calls}  tool_calls={toolbox.calls}")


if __name__ == "__main__":
    main()
