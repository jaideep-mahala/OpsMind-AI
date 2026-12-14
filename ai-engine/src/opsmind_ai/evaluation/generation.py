from opsmind_ai.llm import LLMError, LLMProvider, Message


def fact_recall(answer: str, facts: list[str]) -> float:
    """Fraction of required key facts that appear in the answer (case-insensitive)."""
    if not facts:
        return 1.0
    low = answer.lower()
    return sum(f.lower() in low for f in facts) / len(facts)


JUDGE_SYSTEM = (
    "You are a strict evaluator of retrieval-augmented answers. Reply with exactly one word.\n"
    "SUPPORTED if every factual claim in the ANSWER is backed by the SOURCES.\n"
    "UNSUPPORTED if any claim is not backed by the SOURCES or contradicts them.\n"
    "Ignore style and citation markers like [1]."
)


def judge_faithfulness(llm: LLMProvider, question: str, sources: str, answer: str) -> bool | None:
    """True = supported, False = unsupported, None = judge failed or was unclear."""
    messages = [
        Message("system", JUDGE_SYSTEM),
        Message("user", f"SOURCES:\n{sources}\n\nQUESTION: {question}\n\n"
                        f"ANSWER:\n{answer}\n\nVerdict (one word):"),
    ]
    try:
        verdict = llm.chat(messages, temperature=0.0, max_tokens=8).text.strip().upper()
    except LLMError:
        return None
    if verdict.startswith("UNSUPPORTED"):
        return False
    if verdict.startswith("SUPPORTED"):
        return True
    return None
