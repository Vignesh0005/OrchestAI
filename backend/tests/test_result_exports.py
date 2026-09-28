from io import BytesIO
from zipfile import ZipFile

from pypdf import PdfReader

from app.services.result_exports import build_docx, build_pdf, deduplicate_claims, presentation_markdown


MARKDOWN = """# Launch roadmap

A concise executive summary.

## Recommendations
- Validate the riskiest assumption first.
- Review the [primary source](https://example.com/evidence).

## Milestones
| Phase | Outcome |
|---|---|
| Discovery | Confirm demand |

## Proposed implementation
```python
def normalize(value):
    return value.strip()
```
"""

STRUCTURED = {
    "claims": [{"id": "claim-1", "text": "Demand must be validated.", "status": "verified", "confidence": 0.9, "verification_reason": "Directly supported by the primary source.", "source_refs": ["source-1"]}],
    "sources": [{"id": "source-1", "title": "Primary evidence", "url": "https://example.com/evidence", "provider": "exa"}],
    "datasets": [{
        "title": "Price history", "chart_type": "line", "x_label": "Year", "y_label": "Price", "unit": "USD",
        "series": [{"name": "DDR4", "points": [{"label": "2024", "value": 12.5, "source_id": "source-1"}, {"label": "2025", "value": 14.0, "source_id": "source-1"}]}],
    }],
    "timelines": [{
        "request_id": "release-timeline", "title": "Model release timeline",
        "events": [
            {"date": "2026-02-01", "label": "Claude Opus 5", "source_id": "source-1"},
            {"date": "2026-04-15", "label": "Grok 4.6", "source_id": "source-1"},
        ],
    }],
}


def test_docx_export_is_valid_and_contains_human_readable_evidence() -> None:
    filename, payload = build_docx("Launch roadmap", MARKDOWN, STRUCTURED)
    assert filename == "Launch-roadmap.docx"
    with ZipFile(BytesIO(payload)) as archive:
        document_xml = archive.read("word/document.xml").decode("utf-8")
        assert "Verification and sources" in document_xml
        assert "Table of contents" in document_xml
        assert "Table 1. Report data" in document_xml
        assert "Figure 1. Price history" in document_xml
        assert "Primary evidence" in document_xml
        assert "Directly supported by the primary source" in document_xml
        assert "Model release timeline" in document_xml
        assert "def normalize(value):" in document_xml
        assert "source-1" not in document_xml
        assert any(name.startswith("word/media/") for name in archive.namelist())


def test_pdf_export_is_valid_and_contains_result_and_appendix() -> None:
    filename, payload = build_pdf("Launch roadmap", MARKDOWN, STRUCTURED)
    assert filename == "Launch-roadmap.pdf"
    reader = PdfReader(BytesIO(payload))
    text = "\n".join(page.extract_text() or "" for page in reader.pages)
    assert "Launch roadmap" in text
    assert "Verification and sources" in text
    assert "Table of contents" in text
    assert "Table 1. Report data" in text
    assert "Figure 1. Price history" in text
    assert "Primary evidence" in text
    assert "Directly supported by the primary source" in text
    assert "Model release timeline" in text
    assert "def normalize(value):" in text
    assert "source-1" not in text


def test_presentation_markdown_cleans_legacy_audit_labels() -> None:
    cleaned = presentation_markdown("## Finding\n- **Evidence:** Verified claim 1\n- **Confidence:** high\n- Evidence: No supporting excerpt.\n- Confidence: low\n\nUseful conclusion.")
    assert "Evidence:" not in cleaned
    assert "Confidence:" not in cleaned
    assert "Useful conclusion." in cleaned


def test_export_cleanup_normalizes_unicode_and_deduplicates_semantic_claims() -> None:
    assert presentation_markdown("long‑term and push‑style") == "long-term and push-style"
    claims = [
        {"text": "Device compatibility: responsive sites work on all devices without separate development."},
        {"text": "They work across all devices, eliminating the need for separate iOS/Android builds."},
        {"text": "App store approval can delay feature rollouts."},
    ]
    assert len(deduplicate_claims(claims)) == 2
