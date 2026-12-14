import copy
import operator
import time
from typing import Annotated, TypedDict

from langgraph.graph import END, START, StateGraph

from . import guards, prompts
from .llm_json import ask_json
from .tools import BudgetExceeded, EvidenceStore, ToolBox, UnknownTool


class MeteredLLM:
    """Wraps any LLMProvider and counts calls and tokens (used for cost reporting in Stage 5-style evals)."""

    def __init__(self, llm):
        self._llm, self.model = llm, llm.model
        self.calls = self.prompt_tokens = self.completion_tokens = 0

    def chat(self, messages, **kwargs):
        result = self._llm.chat(messages, **kwargs)
        self.calls += 1
        self.prompt_tokens += result.prompt_tokens or 0
        self.completion_tokens += result.completion_tokens or 0
        return result


class InvestigationState(TypedDict, total=False):
    alert: dict
    evidence: dict
    hypotheses: list
    iteration: int
    report_raw: dict
    stop_reason: str
    report: dict
    trace: Annotated[list, operator.add]       # reducer: node updates are APPENDED, never replaced


class InvestigationAgent:
    def __init__(self, llm, toolbox: ToolBox, *, max_iterations: int = 2, max_seconds: int = 900):
        self.llm, self.toolbox = llm, toolbox
        self.max_iterations, self.max_seconds = max_iterations, max_seconds
        self.store = EvidenceStore()
        self.done: set[tuple[str, str]] = set()
        self.t0 = time.monotonic()
        self.graph = self._build()

    # ------------------------------------------------------------ graph wiring
    def _build(self):
        g = StateGraph(InvestigationState)
        g.add_node("triage", self.triage)
        g.add_node("hypothesize", self.hypothesize)
        g.add_node("investigate", self.investigate)
        g.add_node("evaluate", self.evaluate)
        g.add_node("report", self.report)
        g.add_node("guard", self.guard)
        g.add_edge(START, "triage")
        g.add_edge("triage", "hypothesize")
        g.add_edge("hypothesize", "investigate")
        g.add_edge("investigate", "evaluate")
        g.add_conditional_edges("evaluate", self.route_after_evaluate,
                                {"investigate": "investigate", "report": "report"})
        g.add_edge("report", "guard")
        g.add_edge("guard", END)
        return g.compile()

    def _elapsed(self) -> float:
        return round(time.monotonic() - self.t0, 1)

    def _top_evidence(self, state, limit: int, prefer: set[str] | None = None) -> list[dict]:
        prefer = prefer or set()
        items = list(state["evidence"].values())
        items.sort(key=lambda i: (i["id"] in prefer, i["score"]), reverse=True)
        return items[:limit]

    def _run_search(self, tool: str, query: str, hypothesis_id: str | None = None,
                    triage: bool = False):
        """One tool call, recorded as a trace event. Returns (evidence_ids, event)."""
        key = (tool, query.lower())
        if key in self.done:
            return [], None
        self.done.add(key)
        results = self.toolbox.call(tool, query, triage=triage)
        ids = [self.store.add(e, tool, query) for e in results]
        return ids, {"node": "investigate", "t": self._elapsed(), "hypothesis": hypothesis_id,
                     "tool": tool, "query": query, "found": ids}

    # ------------------------------------------------------------ nodes
    def triage(self, state):
        alert = state["alert"]
        query = f"{alert['title']} {alert.get('description', '')}".strip()[:300]
        tools = ["search_knowledge", "search_incidents"]
        if self.toolbox.time_window:
            tools.append("search_logs")
        events = []
        for tool in tools:
            try:
                _, event = self._run_search(tool, query, triage=True)
            except BudgetExceeded:
                break
            if event:
                events.append({**event, "node": "triage"})
        return {"evidence": self.store.as_dict(), "trace": events}

    def hypothesize(self, state):
        evidence = self._top_evidence(state, 8)
        data = ask_json(self.llm, prompts.hypothesize_messages(state["alert"], evidence), max_tokens=700)
        hypotheses = guards.parse_hypotheses(data)
        if not hypotheses:                                    # the LLM produced nothing usable
            title = state["alert"]["title"][:200]
            hypotheses = guards.parse_hypotheses({"hypotheses": [{
                "statement": "The alert matches a known failure mode in the documentation.",
                "searches": [{"tool": "search_knowledge", "query": title},
                             {"tool": "search_incidents", "query": title}]}]})
        return {"hypotheses": hypotheses, "trace": [{
            "node": "hypothesize", "t": self._elapsed(),
            "hypotheses": [{"id": h["id"], "statement": h["statement"]} for h in hypotheses]}]}

    def investigate(self, state):
        hypotheses = copy.deepcopy(state["hypotheses"])
        events = []
        try:
            for h in hypotheses:
                if h["status"] in ("supported", "refuted"):
                    continue
                for search in h["pending"]:
                    ids, event = self._run_search(search["tool"], search["query"], h["id"])
                    h["linked"] = list(dict.fromkeys(h["linked"] + ids))
                    if event:
                        events.append(event)
                h["pending"] = []
        except (BudgetExceeded, UnknownTool):
            pass
        return {"hypotheses": hypotheses, "evidence": self.store.as_dict(),
                "iteration": state.get("iteration", 0) + 1, "trace": events}

    def evaluate(self, state):
        open_ids = {i for h in state["hypotheses"] for i in h["linked"]}
        evidence = self._top_evidence(state, 12, prefer=open_ids)
        data = ask_json(self.llm, prompts.evaluate_messages(state["alert"], state["hypotheses"], evidence),
                        max_tokens=900)
        hypotheses = guards.verify_evaluations(state["hypotheses"], data, set(state["evidence"]), self.done)
        return {"hypotheses": hypotheses, "trace": [{
            "node": "evaluate", "t": self._elapsed(),
            "results": [{"id": h["id"], "status": h["status"], "supporting": h["supporting"],
                         "next": h["pending"]} for h in hypotheses]}]}

    def _stop_reason(self, state) -> str:
        hyps = state["hypotheses"]
        if any(h["status"] == "supported" for h in hyps):
            return "supported_hypothesis"
        if state.get("iteration", 0) >= self.max_iterations:
            return "max_iterations"
        if self.toolbox.calls >= self.toolbox.max_calls:
            return "tool_budget"
        if time.monotonic() - self.t0 > self.max_seconds:
            return "time_budget"
        if not any(h["pending"] for h in hyps):
            return "no_new_searches"
        return "continue"

    def route_after_evaluate(self, state) -> str:
        return "investigate" if self._stop_reason(state) == "continue" else "report"

    def report(self, state):
        reason = self._stop_reason(state)
        evidence = self._top_evidence(state, 12, prefer={
            i for h in state["hypotheses"] for i in h["supporting"] + h["linked"]})
        raw = ask_json(self.llm, prompts.report_messages(state["alert"], state["hypotheses"], evidence, reason),
                       max_tokens=1200)
        return {"report_raw": raw or {}, "stop_reason": reason,
                "trace": [{"node": "report", "t": self._elapsed()}]}

    def guard(self, state):
        report = guards.build_report(state.get("report_raw"), state["hypotheses"],
                                     state["evidence"], state["stop_reason"])
        return {"report": report, "trace": [{"node": "guard", "t": self._elapsed(),
                                             "warnings": report["warnings"]}]}

    # ------------------------------------------------------------ entry point
    def run(self, alert: dict, on_step=None) -> dict:
        self.t0 = time.monotonic()
        final = {"alert": alert, "evidence": {}, "hypotheses": [], "iteration": 0, "trace": []}
        for state in self.graph.stream(final, config={"recursion_limit": 40}, stream_mode="values"):
            final = state                         # with "values", each step yields the full state
            if on_step:
                on_step(state)
        return final
