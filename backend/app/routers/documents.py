from hashlib import sha256
from io import BytesIO
import csv
from datetime import date, datetime
import json
from pathlib import Path
from typing import Annotated
from uuid import UUID

from docx import Document
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pypdf import PdfReader
from openpyxl import load_workbook
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Task, TaskDocument, User
from app.routers.auth import require_current_user
from app.schemas import TaskDocumentResponse
from app.services.migration import cross_file_notice, detect_local_imports
from app.services.ocr import OCRUnavailableError, extract_image, extract_scanned_pdf

router = APIRouter(prefix="/api/tasks/{task_id}/documents", tags=["documents"])
DbSession = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(require_current_user)]
MAX_FILE_BYTES = 10 * 1024 * 1024
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff", ".bmp"}
ALLOWED_SUFFIXES = {".pdf", ".docx", ".txt", ".csv", ".xlsx", ".py", ".js", ".jsx", ".ts", ".tsx", ".java", ".cs", ".go", ".php", ".rb", ".kt", ".swift", ".rs", *IMAGE_SUFFIXES}
ALLOWED_ACTIVITIES = {"research-report", "planning-strategy", "data-analysis", "code-migration", "software-development"}
MAX_DATA_ROWS = 200_000


def owned_task(task_id: UUID, user: User, db: Session) -> Task:
    task = db.scalar(select(Task).where(Task.id == task_id, Task.user_id == user.id))
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found.")
    if task.activity_id not in ALLOWED_ACTIVITIES:
        raise HTTPException(status_code=409, detail="Documents are not supported for this activity.")
    return task


def extract_text(suffix: str, content: bytes) -> str:
    try:
        if suffix == ".pdf":
            return "\n\n".join(page.extract_text() or "" for page in PdfReader(BytesIO(content)).pages)
        if suffix == ".docx":
            return "\n".join(paragraph.text for paragraph in Document(BytesIO(content)).paragraphs)
        if suffix == ".xlsx":
            raise HTTPException(status_code=415, detail="XLSX is supported only for Data Analysis & Insights.")
        return content.decode("utf-8-sig")
    except Exception as error:
        raise HTTPException(status_code=422, detail="The document could not be safely extracted.") from error


def extract_pdf_with_fallback(content: bytes) -> tuple[str, dict]:
    try:
        reader = PdfReader(BytesIO(content))
        text = "\n\n".join(page.extract_text() or "" for page in reader.pages).strip()
    except Exception as error:
        raise HTTPException(status_code=422, detail="The PDF is malformed and could not be extracted.") from error
    metadata = {"kind": "document", "page_count": len(reader.pages), "ocr_used": False, "ocr_low_confidence": False}
    if len("".join(text.split())) >= 40:
        return text, metadata
    try:
        ocr_text, ocr_metadata = extract_scanned_pdf(content)
    except OCRUnavailableError as error:
        raise HTTPException(status_code=422, detail=f"This PDF appears image-only. {error} Install Tesseract OCR and retry.") from error
    if not ocr_text:
        raise HTTPException(status_code=422, detail="OCR ran but found no readable text in the scanned PDF.")
    return ocr_text, {"kind": "document", **ocr_metadata}


def _infer_type(values: list[object]) -> str:
    present = [value for value in values if value not in (None, "")]
    if not present:
        return "empty"
    if all(isinstance(value, bool) for value in present):
        return "boolean"
    if all(isinstance(value, (int, float)) and not isinstance(value, bool) for value in present):
        return "numeric"
    if all(isinstance(value, (date, datetime)) for value in present):
        return "datetime"
    return "categorical" if len({str(value) for value in present}) <= min(50, max(10, len(present) // 2)) else "text"


def parse_dataset(suffix: str, content: bytes) -> dict:
    try:
        if suffix == ".csv":
            decoded = content.decode("utf-8-sig")
            rows = list(csv.reader(decoded.splitlines()))
            sheet = "CSV"
        elif suffix == ".xlsx":
            workbook = load_workbook(BytesIO(content), read_only=True, data_only=True)
            worksheet = workbook.active
            sheet = worksheet.title
            rows = [list(row) for row in worksheet.iter_rows(values_only=True)]
        else:
            raise HTTPException(status_code=415, detail="Data Analysis accepts CSV or XLSX files only.")
    except (UnicodeDecodeError, csv.Error, ValueError, OSError) as error:
        raise HTTPException(status_code=422, detail="The dataset is malformed and could not be parsed.") from error
    if not rows or not rows[0]:
        raise HTTPException(status_code=422, detail="The dataset has no header row.")
    headers = [str(value).strip() if value is not None else "" for value in rows[0]]
    if any(not header for header in headers) or len(set(headers)) != len(headers):
        raise HTTPException(status_code=422, detail="Dataset column names must be non-empty and unique.")
    data_rows = rows[1:]
    if len(data_rows) > MAX_DATA_ROWS:
        raise HTTPException(status_code=413, detail=f"Datasets may contain at most {MAX_DATA_ROWS:,} rows for the analysis sandbox.")
    sample = data_rows[:1000]
    columns = [
        {"name": header, "inferred_type": _infer_type([row[index] if index < len(row) else None for row in sample])}
        for index, header in enumerate(headers)
    ]
    return {"format": suffix.removeprefix("."), "sheet": sheet, "row_count": len(data_rows), "column_count": len(headers), "columns": columns}


@router.post("", response_model=TaskDocumentResponse, status_code=201)
async def upload_document(task_id: UUID, user: CurrentUser, db: DbSession, file: UploadFile = File(...)):
    task = owned_task(task_id, user, db)
    document_count = db.scalar(select(func.count(TaskDocument.id)).where(TaskDocument.task_id == task.id)) or 0
    if task.activity_id in {"data-analysis", "code-migration"} and document_count >= 1:
        raise HTTPException(status_code=409, detail="This activity accepts exactly one uploaded file.")
    if task.activity_id == "software-development" and document_count >= 3:
        raise HTTPException(status_code=409, detail="Software Design & Code Advisory accepts no more than three related source files.")
    if document_count >= 5:
        raise HTTPException(status_code=409, detail="A task can contain no more than five documents.")
    filename = Path(file.filename or "document").name
    suffix = Path(filename).suffix.lower()
    if suffix not in ALLOWED_SUFFIXES:
        raise HTTPException(status_code=415, detail="Upload a PDF, DOCX, TXT, CSV, XLSX, PNG, JPEG, WebP, TIFF, or BMP file.")
    if task.activity_id == "data-analysis" and suffix not in {".csv", ".xlsx"}:
        raise HTTPException(status_code=415, detail="Data Analysis accepts CSV or XLSX files only.")
    if task.activity_id == "code-migration" and suffix not in {".py", ".js", ".jsx", ".ts", ".tsx", ".java", ".cs", ".go", ".php", ".rb", ".kt", ".swift", ".rs"}:
        raise HTTPException(status_code=415, detail="Upload one supported plain-text source-code file.")
    if task.activity_id == "software-development" and suffix not in {".py", ".js", ".jsx", ".ts", ".tsx", ".java", ".cs", ".go", ".php", ".rb", ".kt", ".swift", ".rs"}:
        raise HTTPException(status_code=415, detail="Software Advisory accepts supported plain-text source-code files only.")
    content = await file.read(MAX_FILE_BYTES + 1)
    await file.close()
    if not content:
        raise HTTPException(status_code=422, detail="The uploaded file is empty.")
    if len(content) > MAX_FILE_BYTES:
        raise HTTPException(status_code=413, detail="Documents must be 10 MB or smaller.")
    if task.activity_id in {"code-migration", "software-development"}:
        try:
            source_code = content.decode("utf-8-sig")
        except UnicodeDecodeError as error:
            raise HTTPException(status_code=422, detail="The source file must be UTF-8 text.") from error
        local_imports = detect_local_imports(filename, source_code)
        structured_metadata = {"kind": "source_code", "local_imports": local_imports, "cross_file_notice": cross_file_notice(local_imports)}
    else:
        structured_metadata = parse_dataset(suffix, content) if task.activity_id == "data-analysis" else None
    if suffix == ".pdf" and task.activity_id not in {"data-analysis", "code-migration", "software-development"}:
        text, structured_metadata = extract_pdf_with_fallback(content)
    elif suffix in IMAGE_SUFFIXES:
        try:
            text, structured_metadata = extract_image(content)
        except OCRUnavailableError as error:
            raise HTTPException(status_code=422, detail=f"The image could not be read with OCR. {error} Install Tesseract OCR and retry.") from error
        if not text:
            raise HTTPException(status_code=422, detail="OCR ran but found no readable text in the image.")
    else:
        text = json.dumps(structured_metadata, ensure_ascii=False) if structured_metadata else extract_text(suffix, content).strip()
    if task.activity_id in {"code-migration", "software-development"}:
        text = source_code
    if not text:
        raise HTTPException(status_code=422, detail="No readable text was found in the document.")
    document = TaskDocument(task_id=task.id, filename=filename[:255], content_type=file.content_type or "application/octet-stream", size_bytes=len(content), sha256=sha256(content).hexdigest(), extracted_text=text, raw_content=content if structured_metadata else None, structured_metadata=structured_metadata)
    db.add(document)
    db.commit()
    db.refresh(document)
    return document


@router.get("", response_model=list[TaskDocumentResponse])
def list_documents(task_id: UUID, user: CurrentUser, db: DbSession):
    owned_task(task_id, user, db)
    return list(db.scalars(select(TaskDocument).where(TaskDocument.task_id == task_id).order_by(TaskDocument.created_at.desc())))
