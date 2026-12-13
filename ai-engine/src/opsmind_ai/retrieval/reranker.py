import math


class CrossEncoderReranker:
    def __init__(self, model_name: str = "BAAI/bge-reranker-base", device: str | None = None,
                 max_length: int = 512):
        from sentence_transformers import CrossEncoder      # lazy: torch loads on first use

        self.model_name = model_name
        self.model = CrossEncoder(model_name, device=device, max_length=max_length)

    def score(self, query: str, passages: list[str]) -> list[float]:
        """Relevance probability (0..1) for each passage, in input order."""
        if not passages:
            return []
        raw = [float(x) for x in self.model.predict(
            [(query, p) for p in passages], batch_size=16, show_progress_bar=False)]
        # Recent sentence-transformers versions already apply a sigmoid for 1-label models.
        # If you ever see values outside 0..1 they are raw logits, so squash them.
        if any(v < 0.0 or v > 1.0 for v in raw):
            raw = [1.0 / (1.0 + math.exp(-v)) for v in raw]
        return raw
