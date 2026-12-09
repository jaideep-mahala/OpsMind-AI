# ai-engine/tests/test_parsers.py
import pymupdf
import pytest

from opsmind_ai.ingestion.parsers import UnsupportedFileType, parse_file


def test_markdown_heading_paths_and_code_fences():
    md = b"# Guide\nintro\n## DB\nPool text\n```bash\n# not a heading\n```\n## Redis\nRedis text"
    doc = parse_file("runbook.md", md)
    assert [s.heading for s in doc.sections] == ["Guide", "Guide > DB", "Guide > Redis"]
    assert "# not a heading" in doc.sections[1].text


def test_pdf_pages_are_tracked():
    pdf = pymupdf.open()
    pdf.new_page().insert_text((72, 72), "Payment service connection pool exhausted")
    doc = parse_file("report.pdf", pdf.tobytes())
    assert doc.sections[0].page == 1
    assert doc.metadata["page_count"] == 1


def test_code_language_detected():
    assert parse_file("Dockerfile", b"FROM python:3.11").metadata["language"] == "dockerfile"
    assert parse_file("deploy.yaml", b"kind: Deployment").metadata["language"] == "yaml"


def test_unsupported_type_rejected():
    with pytest.raises(UnsupportedFileType):
        parse_file("malware.exe", b"MZ")
        