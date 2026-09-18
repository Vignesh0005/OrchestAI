from __future__ import annotations

from io import BytesIO
from pathlib import Path
import shutil

from PIL import Image, UnidentifiedImageError


class OCRUnavailableError(RuntimeError):
    pass


def _tesseract():
    try:
        import pytesseract
    except ImportError as error:
        raise OCRUnavailableError("OCR dependencies are not installed.") from error
    if shutil.which("tesseract") is None:
        windows_binary = Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe")
        if windows_binary.exists():
            pytesseract.pytesseract.tesseract_cmd = str(windows_binary)
    return pytesseract


def _ocr_image(image: Image.Image, *, timeout: int = 30) -> tuple[str, float | None]:
    pytesseract = _tesseract()
    data = pytesseract.image_to_data(image.convert("RGB"), output_type=pytesseract.Output.DICT, timeout=timeout)
    text = " ".join(str(word).strip() for word in data.get("text", []) if str(word).strip())
    confidences: list[float] = []
    for value in data.get("conf", []):
        try:
            confidence = float(value)
        except (TypeError, ValueError):
            continue
        if confidence >= 0:
            confidences.append(confidence)
    average = round(sum(confidences) / len(confidences), 1) if confidences else None
    return text, average


def extract_image(content: bytes, *, max_pixels: int = 25_000_000) -> tuple[str, dict]:
    """Validate and OCR one bounded raster image using local Tesseract."""
    try:
        with Image.open(BytesIO(content)) as opened:
            opened.verify()
        with Image.open(BytesIO(content)) as opened:
            width, height = opened.size
            image_format = str(opened.format or "unknown").lower()
            if width <= 0 or height <= 0 or width * height > max_pixels:
                raise OCRUnavailableError(f"Image dimensions exceed the {max_pixels:,}-pixel OCR limit.")
            text, average = _ocr_image(opened)
    except (UnidentifiedImageError, OSError) as error:
        raise OCRUnavailableError("The uploaded image is malformed or uses an unsupported format.") from error
    except OCRUnavailableError:
        raise
    except Exception as error:
        raise OCRUnavailableError(f"OCR could not process this image ({type(error).__name__}).") from error
    return text.strip(), {
        "kind": "document", "ocr_used": True, "ocr_engine": "tesseract", "ocr_pages": 1,
        "page_count": 1, "ocr_truncated": False, "ocr_average_confidence": average,
        "ocr_low_confidence": average is None or average < 70, "image_width": width,
        "image_height": height, "image_format": image_format,
    }


def extract_scanned_pdf(content: bytes, *, max_pages: int = 20, dpi: int = 200) -> tuple[str, dict]:
    """OCR a bounded number of PDF pages using local PDFium rendering and Tesseract."""
    try:
        import pypdfium2 as pdfium
    except ImportError as error:
        raise OCRUnavailableError("OCR dependencies are not installed.") from error
    _tesseract()
    try:
        document = pdfium.PdfDocument(BytesIO(content))
        page_count = len(document)
        texts: list[str] = []
        confidences: list[float] = []
        for index in range(min(page_count, max_pages)):
            image = document[index].render(scale=dpi / 72).to_pil().convert("RGB")
            text, average = _ocr_image(image)
            texts.append(text)
            if average is not None:
                confidences.append(average)
        average = round(sum(confidences) / len(confidences), 1) if confidences else None
        return "\n\n".join(item for item in texts if item).strip(), {
            "ocr_used": True, "ocr_engine": "tesseract", "ocr_pages": min(page_count, max_pages),
            "page_count": page_count, "ocr_truncated": page_count > max_pages,
            "ocr_average_confidence": average, "ocr_low_confidence": average is None or average < 70,
        }
    except Exception as error:
        raise OCRUnavailableError(f"OCR could not process this PDF ({type(error).__name__}).") from error
