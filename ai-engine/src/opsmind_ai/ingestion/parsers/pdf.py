# .../parsers/pdf.py
import pymupdf

from .base import ParsedDocument, ParsedSection


def parse_pdf(data: bytes) -> ParsedDocument:
    sections, needs_ocr = [], []
    with pymupdf.open(stream=data, filetype="pdf") as pdf:
        if pdf.needs_pass:
            raise ValueError("PDF is password protected")
        for number, page in enumerate(pdf, start=1):
            text = page.get_text("text").strip()
            if len(text) < 20:
                needs_ocr.append(number)
            if text:
                sections.append(ParsedSection(text=text, page=number))
        metadata = {
            "page_count": pdf.page_count,
            "title": (pdf.metadata or {}).get("title") or None,
            "needs_ocr_pages": needs_ocr,
        }
    return ParsedDocument(sections=sections, metadata=metadata)