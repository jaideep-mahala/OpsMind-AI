import hashlib
import re
from collections import Counter

# An identifier like ERR_CONNECTION_REFUSED, redis:6379 or INC-001 is one "compound".
_COMPOUND = re.compile(r"[A-Za-z0-9]+(?:[_\-./:][A-Za-z0-9]+)*")
_SPLIT = re.compile(r"[_\-./:]")
_CAMEL = re.compile(r"(?<=[a-z0-9])(?=[A-Z])")

STOPWORDS = frozenset(
    "a an and are as at be but by for from has have how i if in is it its of on or "
    "that the this to was were what when where which who why will with you your do does".split()
)


def tokenize(text: str) -> list[str]:
    """Lowercase tokens. Compound identifiers are kept whole AND split into parts,
    so both 'ERR_CONNECTION_REFUSED' and 'refused' can match."""
    out: list[str] = []
    for match in _COMPOUND.finditer(text):
        word = match.group(0)
        parts = [p for p in _SPLIT.split(word) if p]
        if len(parts) > 1:
            out.append(word.lower())
        for part in parts:
            pieces = _CAMEL.split(part)            # QueuePool -> Queue, Pool
            if len(pieces) > 1:
                out.append(part.lower())
            out.extend(p.lower() for p in pieces)
    return [t for t in out if t not in STOPWORDS]


def token_id(token: str) -> int:
    """Stable hash into Qdrant's u32 index space (Python's hash() is randomised per process)."""
    return int.from_bytes(hashlib.blake2b(token.encode(), digest_size=4).digest(), "big") & 0x7FFFFFFF


class SparseEncoder:
    """BM25 term weights. Qdrant's IDF modifier supplies the IDF half at query time."""

    def __init__(self, k1: float = 1.2, b: float = 0.75, avg_doc_len: float = 120.0):
        self.k1, self.b, self.avg_doc_len = k1, b, avg_doc_len

    @staticmethod
    def _pack(weights: dict[int, float]) -> tuple[list[int], list[float]]:
        items = sorted(weights.items())
        return [i for i, _ in items], [w for _, w in items]

    def encode_document(self, text: str) -> tuple[list[int], list[float]]:
        tokens = tokenize(text)
        doc_len = len(tokens)
        weights: dict[int, float] = {}
        for token, freq in Counter(tokens).items():
            norm = freq + self.k1 * (1 - self.b + self.b * doc_len / self.avg_doc_len)
            idx = token_id(token)
            weights[idx] = weights.get(idx, 0.0) + freq * (self.k1 + 1) / norm
        return self._pack(weights)

    def encode_query(self, text: str) -> tuple[list[int], list[float]]:
        return self._pack({token_id(t): 1.0 for t in set(tokenize(text))})
