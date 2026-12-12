# ai-engine/src/opsmind_ai/rag/citations.py
import re
from dataclasses import dataclass

_CITATION = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")
_THINK = re.compile(r"<think>.*?</think>", re.DOTALL)


def strip_thinking(text: str) -> str:
    """Safety net in case a reasoning block leaks into the visible answer."""
    text = _THINK.sub("", text)
    if "<think>" in text:                      # unclosed block: discard from the tag onward
        text = text.split("<think>")[0]
    return text.strip()


@dataclass
class CitationCheck:
    cited: list[int]       # valid source numbers the answer references
    invalid: list[int]     # numbers that don't correspond to any source


def validate_citations(answer: str, n_sources: int) -> CitationCheck:
    cited: set[int] = set()
    invalid: set[int] = set()
    for match in _CITATION.finditer(answer):
        for raw in re.split(r"\s*,\s*", match.group(1)):
            n = int(raw)
            if n == 0:                         # most likely code like arr[0], not a citation
                continue
            (cited if 1 <= n <= n_sources else invalid).add(n)
    return CitationCheck(sorted(cited), sorted(invalid))