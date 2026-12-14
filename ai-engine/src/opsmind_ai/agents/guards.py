import re

from .tools import TOOL_SPECS

STATUSES = {"supported", "refuted", "inconclusive"}
CONF = ("low", "medium", "high")

_HIGH = re.compile(
    r"kubectl\s+delete|rm\s+-rf|drop\s+(table|database)|\btruncate\b|delete\s+from|"
    r"terraform\s+destroy|helm\s+(uninstall|delete)|flush(all|db)|docker\s+system\s+prune|--force",
    re.IGNORECASE)
_MEDIUM = re.compile(
    r"\b(restart|roll\s?back|rollout|scale|redeploy|deploy|raise|increase|decrease|patch|apply|"
    r"kill|failover|evict|flush|reload|drain|cordon)\b", re.IGNORECASE)


def classify_action(text: str) -> str:
    if _HIGH.search(text):
        return "high"
    if _MEDIUM.search(text):
        return "medium"
    return "low"


def _as_list(value) -> list:
    return value if isinstance(value, list) else []


def _valid_ids(value, valid: set[str]) -> list[str]:
    seen: list[str] = []
    for raw in _as_list(value):
        eid = str(raw).strip().upper()
        if eid in valid and eid not in seen:
            seen.append(eid)
    return seen


def parse_searches(value, max_searches: int = 3) -> list[dict]:
    """Keep only whitelisted tools with a usable query. Unknown tools are silently dropped."""
    out = []
    for item in _as_list(value):
        if not isinstance(item, dict):
            continue
        tool, query = item.get("tool"), str(item.get("query", "")).strip()[:200]
        if tool in TOOL_SPECS and query:
            out.append({"tool": tool, "query": query})
    return out[:max_searches]


def parse_hypotheses(data: dict | None, max_hypotheses: int = 3) -> list[dict]:
    hypotheses = []
    for item in _as_list((data or {}).get("hypotheses"))[:max_hypotheses]:
        if not isinstance(item, dict):
            continue
        statement = str(item.get("statement", "")).strip()[:300]
        if not statement:
            continue
        searches = parse_searches(item.get("searches")) or [
            {"tool": "search_knowledge", "query": statement[:200]}]
        hypotheses.append({
            "id": f"H{len(hypotheses) + 1}", "statement": statement, "status": "open",
            "confidence": "low", "supporting": [], "contradicting": [], "reasoning": "",
            "pending": searches, "linked": [],
        })
    return hypotheses


def verify_evaluations(hypotheses: list[dict], data: dict | None, valid_ids: set[str],
                       done: set[tuple[str, str]]) -> list[dict]:
    """Apply the LLM's judgement only where the evidence it cites really exists."""
    by_id = {e.get("id"): e for e in _as_list((data or {}).get("evaluations"))
             if isinstance(e, dict)}
    out = []
    for h in hypotheses:
        h = dict(h)
        ev = by_id.get(h["id"])
        if not ev:
            h.update(status="inconclusive", confidence="low", pending=[],
                     reasoning="No evaluation was produced for this hypothesis.")
            out.append(h)
            continue
        status = ev.get("status") if ev.get("status") in STATUSES else "inconclusive"
        support = _valid_ids(ev.get("supporting"), valid_ids)
        against = _valid_ids(ev.get("contradicting"), valid_ids)
        note = ""
        if status == "supported" and not support:
            status, note = "inconclusive", " [downgraded: no valid supporting evidence cited]"
        if status == "refuted" and not against:
            status, note = "inconclusive", " [downgraded: no valid contradicting evidence cited]"
        pending = []
        if status == "inconclusive":
            pending = [s for s in parse_searches(ev.get("next_searches"), 2)
                       if (s["tool"], s["query"].lower()) not in done]
        h.update(
            status=status,
            confidence=ev.get("confidence") if ev.get("confidence") in CONF else "low",
            supporting=support, contradicting=against, pending=pending,
            reasoning=str(ev.get("reasoning", ""))[:500] + note,
        )
        out.append(h)
    return out


def cap_confidence(requested: str, evidence_ids: list[str], evidence: dict[str, dict]) -> str:
    """The LLM's self-reported confidence is capped by what the evidence can justify."""
    if not evidence_ids:
        return "low"
    level = CONF.index(requested) if requested in CONF else 0
    docs = {evidence[i]["document_id"] for i in evidence_ids}
    types = {evidence[i]["doc_type"] for i in evidence_ids}
    cap = 2
    if len(docs) < 2:                      # a single source is never "high"
        cap = 1
    if not types & {"log", "code"}:        # no evidence from the current system, only docs and history
        cap = min(cap, 1)
    return CONF[min(level, cap)]


def build_report(raw: dict | None, hypotheses: list[dict], evidence: dict[str, dict],
                 stop_reason: str) -> dict:
    raw = raw if isinstance(raw, dict) else {}
    valid = set(evidence)
    warnings: list[str] = []
    supported = [h for h in hypotheses if h["status"] == "supported"]

    rc_raw = raw.get("root_cause") if isinstance(raw.get("root_cause"), dict) else {}
    if supported:
        top = supported[0]
        statement = str(rc_raw.get("statement", "")).strip() or top["statement"]
        ids = _valid_ids(rc_raw.get("evidence_ids"), valid) or top["supporting"]
        requested = min(
            (c for c in (rc_raw.get("confidence"), top["confidence"]) if c in CONF),
            key=CONF.index, default="low")
        root_cause = {"statement": statement, "evidence_ids": ids,
                      "confidence": cap_confidence(requested, ids, evidence)}
        if requested != root_cause["confidence"]:
            warnings.append(f"confidence_capped:{requested}->{root_cause['confidence']}")
    else:
        root_cause = {"statement": None, "evidence_ids": [], "confidence": "low"}
        warnings.append("no_supported_hypothesis")

    actions = []
    for item in _as_list(raw.get("recommended_actions"))[:6]:
        if not isinstance(item, dict) or not str(item.get("description", "")).strip():
            continue
        description = str(item["description"]).strip()[:400]
        actions.append({
            "index": len(actions), "description": description,
            "risk": classify_action(description),
            "evidence_ids": _valid_ids(item.get("evidence_ids"), valid),
            "requires_approval": True,       # always: nothing the agent proposes may run unreviewed
        })
    if any(a["risk"] == "high" for a in actions):
        warnings.append("high_risk_action_proposed")

    referenced = set(root_cause["evidence_ids"])
    for a in actions:
        referenced |= set(a["evidence_ids"])
    for h in supported:
        referenced |= set(h["supporting"])

    return {
        "summary": str(raw.get("summary", "")).strip()[:800],
        "undetermined": not supported,
        "root_cause": root_cause,
        "contributing_factors": [str(x)[:300] for x in _as_list(raw.get("contributing_factors"))[:5]],
        "recommended_actions": actions,
        "open_questions": [str(x)[:300] for x in _as_list(raw.get("open_questions"))[:5]],
        "hypotheses": [{k: h[k] for k in ("id", "statement", "status", "confidence", "supporting",
                                           "contradicting", "reasoning")} for h in hypotheses],
        "evidence": {i: evidence[i] for i in sorted(referenced)},
        "warnings": warnings,
        "stop_reason": stop_reason,
        "needs_human_review": True,
    }
