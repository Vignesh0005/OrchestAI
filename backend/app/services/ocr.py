from __future__ import annotations

from io import BytesIO
from pathlib import Path
import shutil


class OCRUnavailableError(RuntimeError):
    pass


def extract_scanned_pdf(content: bytes, *, max_pages: int = 20, dpi: int = 200) -> tuple[str, dict]:
    """OCR a bounded number of PDF pages using local PDFium rendering and Tesseract."""
    try:
        import pypdfium2 as pdfium
        import pytesseract
    except ImportError as error:
        raise OCRUnavailableError("OCR dependencies are not installed.") from error
    if shutil.which("tesseract") is None:
        windows_binary = Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe")
        if windows_binary.exists():
            pytesseract.pytesseract.tesseract_cmd = str(windows_binary)
    try:
        document = pdfium.PdfDocument(BytesIO(content))
        page_count = len(document)
        texts: list[str] = []
        confidences: list[float] = []
        for index in range(min(page_count, max_pages)):
            image = document[index].render(scale=dpi / 72).to_pil().convert("RGB")
            data = pytesseract.image_to_data(image, output_type=pytesseract.Output.DICT, timeout=30)
            texts.append(" ".join(str(word).strip() for word in data.get("text", []) if str(word).strip()))
            for value in data.get("conf", []):
                try:
                    confidence = float(value)
                except (TypeError, ValueError):
                    continue
                if confidence >= 0:
                    confidences.append(confidence)
        average = round(sum(confidences) / len(confidences), 1) if confidences else None
        return "\n\n".join(item for item in texts if item).strip(), {
            "ocr_used": True, "ocr_engine": "tesseract", "ocr_pages": min(page_count, max_pages),
            "page_count": page_count, "ocr_truncated": page_count > max_pages,
            "ocr_average_confidence": average, "ocr_low_confidence": average is None or average < 70,
        }
    except Exception as error:
        raise OCRUnavailableError(f"OCR could not process this PDF ({type(error).__name__}).") from error
