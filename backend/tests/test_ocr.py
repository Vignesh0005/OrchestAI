from io import BytesIO

from reportlab.pdfgen import canvas
from PIL import Image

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


def test_direct_image_ocr_validates_dimensions_and_returns_confidence(monkeypatch) -> None:
    buffer = BytesIO()
    Image.new("RGB", (320, 120), "white").save(buffer, format="PNG")
    monkeypatch.setattr("app.services.ocr._ocr_image", lambda image: ("Invoice total 42", 88.5))
    text, metadata = documents.extract_image(buffer.getvalue())
    assert text == "Invoice total 42"
    assert metadata["image_format"] == "png"
    assert metadata["ocr_average_confidence"] == 88.5
    assert metadata["ocr_low_confidence"] is False


def test_direct_image_ocr_rejects_malformed_content() -> None:
    try:
        documents.extract_image(b"not-an-image")
    except documents.OCRUnavailableError as error:
        assert "malformed" in str(error)
    else:
        raise AssertionError("Malformed images must be rejected.")
