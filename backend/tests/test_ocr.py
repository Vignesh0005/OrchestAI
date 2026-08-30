from io import BytesIO

from reportlab.pdfgen import canvas

from app.routers import documents


def _pdf_with_text(text: str) -> bytes:
    buffer = BytesIO()
    page = canvas.Canvas(buffer)
    page.drawString(72, 720, text)
    page.save()
    return buffer.getvalue()


def test_text_pdf_does_not_invoke_ocr(monkeypatch) -> None:
    monkeypatch.setattr(documents, "extract_scanned_pdf", lambda _: (_ for _ in ()).throw(AssertionError("OCR should not run")))
    text, metadata = documents.extract_pdf_with_fallback(_pdf_with_text("This PDF contains enough ordinary selectable text for extraction without OCR."))
    assert "selectable text" in text
    assert metadata["ocr_used"] is False


def test_image_only_pdf_uses_ocr_fallback(monkeypatch) -> None:
    monkeypatch.setattr(documents, "extract_scanned_pdf", lambda _: ("Scanned invoice total 42", {"ocr_used": True, "ocr_engine": "tesseract", "ocr_pages": 1, "page_count": 1, "ocr_truncated": False, "ocr_average_confidence": 91.0, "ocr_low_confidence": False}))
    text, metadata = documents.extract_pdf_with_fallback(_pdf_with_text(""))
    assert text == "Scanned invoice total 42"
    assert metadata["ocr_used"] is True
    assert metadata["ocr_average_confidence"] == 91.0
