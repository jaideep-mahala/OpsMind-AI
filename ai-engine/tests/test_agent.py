import json

from opsmind_ai.agents import InvestigationAgent, ToolBox
from opsmind_ai.agents.guards import (build_report, cap_confidence, classify_action,
                                      parse_hypotheses, verify_evaluations)
from opsmind_ai.agents.llm_json import extract_json
from opsmind_ai.llm import LLMResult
from opsmind_ai.retrieval import Evidence


# ---------- fakes ----------
class ScriptedLLM:
    model = "scripted"

    def __init__(self, replies):
        self.replies, self.calls = list(replies), 0

    def chat(self, messages, **kwargs):
        self.calls += 1
        reply = self.replies.pop(0)
        text = reply if isinstance(reply, str) else json.dumps(reply)
        return LLMResult(text=text, model="scripted", prompt_tokens=1, completion_tokens=1, latency_ms=1)


class FakeRetriever:
    """Returns one strong piece of evidence per document type."""

    def retrieve(self, query, org_id, *, doc_types=None, **kwargs):
        t = (doc_types or ["runbook"])[0]
        return [Evidence(n=1, chunk_id=f"{t}-1", document_id=f"doc-{t}", filename=f"{t}.md",
                         doc_type=t, heading="H", page=None, score=0.9,
                         matched_text=f"text about {t}", context="ctx", rerank_score=0.9)]


def agent(replies, **kwargs):
    return InvestigationAgent(ScriptedLLM(replies), ToolBox(FakeRetriever(), "org"), **kwargs)


ALERT = {"title": "payment-service 503 error rate above 5%"}
HYP = {"hypotheses": [{"statement": "DB pool exhausted",
                       "searches": [{"tool": "search_logs", "query": "QueuePool"}]}]}


def evaluation(status, supporting=(), next_searches=()):
    return {"evaluations": [{"id": "H1", "status": status, "confidence": "high",
                             "supporting": list(supporting), "contradicting": [],
                             "reasoning": "r", "next_searches": list(next_searches)}]}


REPORT = {"summary": "s",
          "root_cause": {"statement": "Pool exhausted", "evidence_ids": ["E3", "E4"], "confidence": "high"},
          "recommended_actions": [
              {"description": "Raise DB_POOL_SIZE and restart the pods", "evidence_ids": ["E4"]},
              {"description": "kubectl delete namespace production", "evidence_ids": []}],
          "open_questions": []}


# ---------- helpers ----------
def test_extract_json_tolerates_fences_and_chatter():
    assert extract_json('Sure!\n```json\n{"a": {"b": 1}}\n```\nDone') == {"a": {"b": 1}}
    assert extract_json('{"text": "has } brace"} trailing') == {"text": "has } brace"}
    assert extract_json("no json here") is None


def test_unknown_tools_are_dropped_and_default_search_added():
    hyps = parse_hypotheses({"hypotheses": [{"statement": "X",
                                             "searches": [{"tool": "run_shell", "query": "rm -rf /"}]}]})
    assert hyps[0]["pending"] == [{"tool": "search_knowledge", "query": "X"}]


def test_supported_without_valid_evidence_is_downgraded():
    hyps = parse_hypotheses(HYP)
    out = verify_evaluations(hyps, evaluation("supported", ["E99"]), {"E1"}, set())
    assert out[0]["status"] == "inconclusive" and out[0]["supporting"] == []


def test_confidence_cap():
    ev = {"E1": {"document_id": "a", "doc_type": "runbook"},
          "E2": {"document_id": "b", "doc_type": "incident_report"},
          "E3": {"document_id": "c", "doc_type": "log"}}
    assert cap_confidence("high", [], ev) == "low"
    assert cap_confidence("high", ["E1", "E2"], ev) == "medium"       # no current-system evidence
    assert cap_confidence("high", ["E3"], ev) == "medium"             # single source
    assert cap_confidence("high", ["E1", "E3"], ev) == "high"


def test_action_risk_classification():
    assert classify_action("kubectl delete namespace production") == "high"
    assert classify_action("Raise the pool size and restart the pods") == "medium"
    assert classify_action("Check active connections on payment-db") == "low"


def test_report_without_supported_hypothesis_is_undetermined():
    hyps = parse_hypotheses(HYP)
    report = build_report(REPORT, hyps, {}, "max_iterations")
    assert report["undetermined"] and report["root_cause"]["statement"] is None


# ---------- the whole graph ----------
def test_full_investigation_loops_once_then_reports():
    a = agent([HYP,
               evaluation("inconclusive", next_searches=[{"tool": "search_configs", "query": "DB_POOL_SIZE"}]),
               evaluation("supported", ["E3", "E4"]),
               REPORT])
    final = a.run(ALERT)
    report = final["report"]
    assert a.llm.calls == 4 and final["iteration"] == 2
    assert report["stop_reason"] == "supported_hypothesis"
    assert report["root_cause"]["confidence"] == "high"        # log + config from different documents
    assert [x["risk"] for x in report["recommended_actions"]] == ["medium", "high"]
    assert all(x["requires_approval"] for x in report["recommended_actions"])
    assert "high_risk_action_proposed" in report["warnings"]
    assert [e["node"] for e in final["trace"]][-2:] == ["report", "guard"]


def test_budget_stops_the_loop():
    a = agent([HYP,
               evaluation("inconclusive", next_searches=[{"tool": "search_configs", "query": "x"}]),
               REPORT], max_iterations=1)
    final = a.run(ALERT)
    assert final["report"]["stop_reason"] == "max_iterations" and final["report"]["undetermined"]


def test_garbage_llm_output_does_not_crash():
    a = agent(["not json", "still not json",          # hypothesize + its retry
               "nope", "nope",                         # evaluate + retry
               "bad", "bad"])                          # report + retry
    final = a.run(ALERT)
    assert final["report"]["undetermined"] and final["report"]["needs_human_review"]


class ScoreRetriever:
    def __init__(self, dense):
        self.dense = dense

    def retrieve(self, query, org_id, *, doc_types=None, **kwargs):
        t = (doc_types or ["log"])[0]
        return [Evidence(n=1, chunk_id="c1", document_id="d1", filename="x.log",
                         doc_type=t, heading=None, page=None, score=self.dense,
                         matched_text="text", context="ctx", dense_score=self.dense)]


def test_toolbox_relevance_floor_drops_offtopic_chunks():
    assert ToolBox(ScoreRetriever(0.68), "org", min_score=0.72).call("search_logs", "kafka lag") == []
    assert len(ToolBox(ScoreRetriever(0.85), "org", min_score=0.72).call("search_logs", "pool")) == 1


def test_triage_floor_is_looser_than_investigate_floor():
    box = ToolBox(ScoreRetriever(0.68), "org", min_score=0.72, triage_min_score=0.67)
    assert len(box.call("search_incidents", "session", triage=True)) == 1
    assert box.call("search_incidents", "session") == []
