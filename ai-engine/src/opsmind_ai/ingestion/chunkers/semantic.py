import re

import numpy as np

from opsmind_ai.ingestion.parsers import ParsedDocument

from .base import Chunk
from .recursive import split_text

_SENTENCE = re.compile(r"(?<=[.!?])\s+|\n+")


def split_sentences(text: str) -> list[str]:
    return [s.strip() for s in _SENTENCE.split(text) if s and s.strip()]


def semantic_chunks(doc: ParsedDocument, embed_fn, *, max_chars: int = 1500,
                    min_chars: int = 200, percentile: int = 20) -> list[Chunk]:
    chunks: list[Chunk] = []

    def emit(text: str, sec) -> None:
        chunks.append(Chunk(ref=f"c{len(chunks)}", text=text,
                            heading=sec.heading, page=sec.page))

    for sec in doc.sections:
        sentences = split_sentences(sec.text)
        if len(sentences) < 3:
            for piece in split_text(sec.text, max_chars, 0):
                emit(piece, sec)
            continue
        vecs = np.asarray(embed_fn(sentences), dtype=float)   # must be L2-normalised
        sims = (vecs[:-1] * vecs[1:]).sum(axis=1)             # cosine of neighbours
        threshold = np.percentile(sims, percentile)
        cur, cur_len = [sentences[0]], len(sentences[0])
        for i, sentence in enumerate(sentences[1:]):
            topic_shift = sims[i] < threshold
            if (topic_shift and cur_len >= min_chars) or cur_len + len(sentence) > max_chars:
                emit(" ".join(cur), sec)
                cur, cur_len = [], 0
            cur.append(sentence)
            cur_len += len(sentence) + 1
        if cur:
            emit(" ".join(cur), sec)
    return chunks