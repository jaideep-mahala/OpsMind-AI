from datetime import datetime

TOOL_SPECS = {
    "search_knowledge": "Search runbooks, architecture docs and general documentation.",
    "search_incidents": "Search past incident reports for similar situations.",
    "search_logs": "Search log chunks. Limited to the alert's time window when one is set.",
    "search_configs": "Search configuration files, Dockerfiles and source code.",
}
DOC_TYPES = {
    "search_knowledge": ["runbook", "architecture_doc", "other"],
    "search_incidents": ["incident_report"],
    "search_logs": ["log"],
    "search_configs": ["code"],
}


class UnknownTool(Exception):
    pass


class BudgetExceeded(Exception):
    pass


def parse_time_window(alert: dict) -> tuple[datetime | None, datetime | None] | None:
    def parse(value):
        return datetime.fromisoformat(value.replace("Z", "+00:00")) if value else None
    start, end = parse(alert.get("time_from")), parse(alert.get("time_to"))
    return (start, end) if (start or end) else None


class EvidenceStore:
    """Numbers evidence E1, E2, ... and dedupes by chunk, so the LLM can cite stable IDs."""

    def __init__(self, snippet_chars: int = 900):
        self.snippet_chars = snippet_chars
        self.items: dict[str, dict] = {}
        self._by_chunk: dict[str, str] = {}

    def add(self, e, tool: str, query: str) -> str:
        if e.chunk_id in self._by_chunk:
            return self._by_chunk[e.chunk_id]
        eid = f"E{len(self.items) + 1}"
        self._by_chunk[e.chunk_id] = eid
        relevance = (e.rerank_score if e.rerank_score is not None
                     else e.dense_score if e.dense_score is not None else e.score)
        self.items[eid] = {
            "id": eid, "tool": tool, "query": query, "chunk_id": e.chunk_id,
            "document_id": e.document_id, "filename": e.filename, "doc_type": e.doc_type,
            "heading": e.heading, "text": e.matched_text[: self.snippet_chars],
            "score": round(float(relevance), 4), "meta": dict(e.meta),
        }
        return eid

    def as_dict(self) -> dict[str, dict]:
        return {k: dict(v) for k, v in self.items.items()}


class ToolBox:
    """The ONLY things the agent can do. Every tool is a tenant-filtered, read-only search."""

    def __init__(self, retriever, org_id: str, *, time_window=None, min_score: float = 0.35,
                 triage_min_score: float | None = None, min_rerank_score: float = 0.05,
                 top_k: int = 4, max_calls: int = 12):
        self.retriever, self.org_id, self.time_window = retriever, org_id, time_window
        self.min_score, self.min_rerank_score = min_score, min_rerank_score
        self.triage_min_score = min_score if triage_min_score is None else triage_min_score
        self.top_k, self.max_calls, self.calls = top_k, max_calls, 0

    def _relevant(self, e, floor: float) -> bool:
        """Same relevance rule as the RAG gate: only keep evidence that clears the bar."""
        if e.rerank_score is not None:
            return e.rerank_score >= self.min_rerank_score
        signal = e.dense_score if e.dense_score is not None else e.score
        return signal >= floor

    def call(self, tool: str, query: str, *, triage: bool = False) -> list:
        if tool not in TOOL_SPECS:
            raise UnknownTool(tool)
        if self.calls >= self.max_calls:
            raise BudgetExceeded("tool call budget exhausted")
        self.calls += 1
        window = self.time_window if tool == "search_logs" else None
        results = self.retriever.retrieve(query, self.org_id, top_k=self.top_k,
                                          doc_types=DOC_TYPES[tool], time_window=window)
        floor = self.triage_min_score if triage else self.min_score
        return [e for e in results if self._relevant(e, floor)]
