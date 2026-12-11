from dataclasses import dataclass, field


@dataclass
class Chunk:
    ref: str                          # local label: "c12" or "p3"
    text: str
    heading: str | None = None        # heading path, or code symbol like "def charge_card"
    page: int | None = None
    parent_ref: str | None = None
    is_parent: bool = False
    meta: dict = field(default_factory=dict)
    # filled in by chunk_document():
    id: str = ""
    parent_id: str | None = None
    index: int = 0


def embedding_text(chunk: Chunk, title: str | None = None) -> str:
    """What gets embedded: the chunk plus where it came from.

    A chunk that says "Raise the pool size" means little alone. Prefixed with
    "payment-service-runbook.md > Connection timeouts" it becomes searchable.
    This is a cheap version of 'contextual retrieval'.
    """
    header = " > ".join(p for p in (title, chunk.heading) if p)
    return f"{header}\n\n{chunk.text}" if header else chunk.text