# ai-engine/src/opsmind_ai/retrieval/context_builder.py
import re
from html import escape

from .retriever import Evidence

_TAG = re.compile(r"<(/?)source", re.IGNORECASE)


def _neutralise(text: str) -> str:
    """Stop retrieved text from closing or forging our <source> delimiters."""
    return _TAG.sub(lambda m: f"<\u200b{m.group(1)}source", text)


def build_context(evidence: list[Evidence], max_chars: int = 12000,
                  per_source_chars: int = 4000) -> tuple[str, list[Evidence]]:
    blocks: list[str] = []
    used: list[Evidence] = []
    total = 0
    for ev in evidence:
        attrs = f'id="{ev.n}" file="{escape(ev.filename)}"'
        if ev.heading:
            attrs += f' section="{escape(ev.heading)}"'
        if ev.page:
            attrs += f' page="{ev.page}"'
        block = f"<source {attrs}>\n{_neutralise(ev.context[:per_source_chars])}\n</source>"
        if used and total + len(block) > max_chars:
            break
        blocks.append(block)
        used.append(ev)
        total += len(block)
    return "<sources>\n" + "\n\n".join(blocks) + "\n</sources>", used