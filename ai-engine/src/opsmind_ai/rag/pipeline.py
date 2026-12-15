# ai-engine/src/opsmind_ai/rag/pipeline.py
import time
from dataclasses import dataclass, field

from opsmind_ai.llm import LLMProvider, Message
from opsmind_ai.retrieval import Evidence, build_context
from opsmind_ai.safety import apply_output_guards

from .citations import strip_thinking, validate_citations
from .prompts import ABSTAIN_MESSAGE, ABSTAIN_TOKEN, PROMPT_VERSION, build_messages


def _ms(start: float) -> int:
    return int((time.perf_counter() - start) * 1000)


@dataclass
class RagAnswer:
    answer: str
    abstained: bool
    abstain_reason: str | None
    evidence: list[Evidence]            # exactly what the model was shown
    cited: list[int]
    warnings: list[str]
    model: str | None
    prompt_version: str
    prompt_tokens: int | None
    completion_tokens: int | None
    retrieval_ms: int
    generation_ms: int


@dataclass
class Prepared:
    evidence: list[Evidence]
    messages: list[Message] | None
    retrieval_ms: int
    early: RagAnswer | None = None      # set when we abstain before calling the LLM


class RagPipeline:
    def __init__(self, retriever, llm: LLMProvider, *, top_k: int = 5, candidate_k: int = 20,
                 min_score: float = 0.35, min_rerank_score: float = 0.05,
                 max_context_chars: int = 12000, max_tokens: int = 800, temperature: float = 0.2):
        self.retriever = retriever
        self.llm = llm
        self.top_k, self.candidate_k = top_k, candidate_k
        self.min_score = min_score
        self.min_rerank_score = min_rerank_score
        self.max_context_chars = max_context_chars
        self.max_tokens, self.temperature = max_tokens, temperature

    def _passes_gate(self, evidence: list[Evidence]) -> bool:
        """Is at least one source relevant enough to even ask the LLM?
        Reranked evidence is judged by the cross-encoder; otherwise by dense cosine."""
        for e in evidence:
            if e.rerank_score is not None:
                if e.rerank_score >= self.min_rerank_score:
                    return True
            else:
                signal = e.dense_score if e.dense_score is not None else e.score
                if signal >= self.min_score:
                    return True
        return False

    def _abstained(self, reason: str, evidence: list[Evidence], retrieval_ms: int, *,
                   model=None, prompt_tokens=None, completion_tokens=None,
                   generation_ms: int = 0) -> RagAnswer:
        return RagAnswer(
            answer=ABSTAIN_MESSAGE, abstained=True, abstain_reason=reason, evidence=evidence,
            cited=[], warnings=[], model=model, prompt_version=PROMPT_VERSION,
            prompt_tokens=prompt_tokens, completion_tokens=completion_tokens,
            retrieval_ms=retrieval_ms, generation_ms=generation_ms,
        )

    def prepare(self, question: str, org_id: str, doc_types: list[str] | None = None,
                time_window=None) -> Prepared:
        start = time.perf_counter()
        evidence = self.retriever.retrieve(question, org_id, top_k=self.top_k,
                                           candidate_k=self.candidate_k, doc_types=doc_types,
                                           time_window=time_window)
        retrieval_ms = _ms(start)
        if not evidence:
            return Prepared([], None, retrieval_ms, self._abstained("no_results", [], retrieval_ms))
        if not self._passes_gate(evidence):        # gate 1
            return Prepared(evidence, None, retrieval_ms,
                            self._abstained("low_retrieval_score", evidence, retrieval_ms))
        context, used = build_context(evidence, self.max_context_chars)
        return Prepared(used, build_messages(question, context), retrieval_ms)

    def finalize(self, prepared: Prepared, text: str, *, model: str, prompt_tokens,
                 completion_tokens, generation_ms: int) -> RagAnswer:
        text = strip_thinking(text)
        usage = dict(model=model, prompt_tokens=prompt_tokens,
                     completion_tokens=completion_tokens, generation_ms=generation_ms)
        if not text:
            return self._abstained("empty_generation", prepared.evidence,
                                   prepared.retrieval_ms, **usage)
        if text.upper().startswith(ABSTAIN_TOKEN):   # gate 2: the model says evidence is insufficient
            return self._abstained("model_insufficient_evidence", prepared.evidence,
                                   prepared.retrieval_ms, **usage)
        text, guard_warnings = apply_output_guards(text, prepared.evidence)
        check = validate_citations(text, len(prepared.evidence))
        warnings = list(guard_warnings)
        if check.invalid:
            warnings.append(f"invalid_citation_numbers:{check.invalid}")
        if not check.cited:
            warnings.append("answer_has_no_valid_citations")
        return RagAnswer(
            answer=text, abstained=False, abstain_reason=None, evidence=prepared.evidence,
            cited=check.cited, warnings=warnings, prompt_version=PROMPT_VERSION,
            retrieval_ms=prepared.retrieval_ms, **usage,
        )

    def answer(self, question: str, org_id: str, doc_types: list[str] | None = None,
               time_window=None) -> RagAnswer:
        prepared = self.prepare(question, org_id, doc_types, time_window)
        if prepared.early:
            return prepared.early
        result = self.llm.chat(prepared.messages, temperature=self.temperature,
                               max_tokens=self.max_tokens)
        return self.finalize(prepared, result.text, model=result.model,
                             prompt_tokens=result.prompt_tokens,
                             completion_tokens=result.completion_tokens,
                             generation_ms=result.latency_ms)