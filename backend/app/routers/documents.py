from hashlib import sha256
from io import BytesIO
from pathlib import Path
from typing import Annotated
from uuid import UUID

from docx import Document
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pypdf import PdfReader
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Task, TaskDocument, User
from app.routers.auth import require_current_user
from app.schemas import TaskDocumentResponse

router = APIRouter(prefix="/api/tasks/{task_id}/documents", tags=["documents"])
DbSession = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(require_current_user)]
MAX_FILE_BYTES = 10 * 1024 * 1024
ALLOWED_SUFFIXES = {".pdf", ".docx", ".txt", ".csv"}
ALLOWED_ACTIVITIES = {"research-report", "planning-strategy"}


def owned_task(task_id: UUID, user: User, db: Session) -> Task:
    task = db.scalar(select(Task).where(Task.id == task_id, Task.user_id == user.id))
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found.")
    if task.activity_id not in ALLOWED_ACTIVITIES:
        raise HTTPException(status_code=409, detail="Documents are supported only for Research & Report and Planning & Strategy.")
    return task


def extract_text(suffix: str, content: bytes) -> str:
    try:
        if suffix == ".pdf":
            return "\n\n".join(page.extract_text() or "" for page in PdfReader(BytesIO(content)).pages)
        if suffix == ".docx":
            return "\n".join(paragraph.text for paragraph in Document(BytesIO(content)).paragraphs)
        return content.decode("utf-8-sig")
    except Exception as error:
        raise HTTPException(status_code=422, detail="The document could not be safely extracted.") from error


@router.post("", response_model=TaskDocumentResponse, status_code=201)
async def upload_document(task_id: UUID, user: CurrentUser, db: DbSession, file: UploadFile = File(...)):
    task = owned_task(task_id, user, db)
    document_count = db.scalar(select(func.count(TaskDocument.id)).where(TaskDocument.task_id == task.id)) or 0
    if document_count >= 5:
        raise HTTPException(status_code=409, detail="A task can contain no more than five documents.")
    filename = Path(file.filename or "document").name
    suffix = Path(filename).suffix.lower()
    if suffix not in ALLOWED_SUFFIXES:
        raise HTTPException(status_code=415, detail="Upload a PDF, DOCX, TXT, or CSV file.")
    content = await file.read(MAX_FILE_BYTES + 1)
    await file.close()
    if not content:
        raise HTTPException(status_code=422, detail="The uploaded file is empty.")
    if len(content) > MAX_FILE_BYTES:
        raise HTTPException(status_code=413, detail="Documents must be 10 MB or smaller.")
    text = extract_text(suffix, content).strip()
    if not text:
        raise HTTPException(status_code=422, detail="No readable text was found in the document.")
    document = TaskDocument(task_id=task.id, filename=filename[:255], content_type=file.content_type or "application/octet-stream", size_bytes=len(content), sha256=sha256(content).hexdigest(), extracted_text=text)
    db.add(document)
    db.commit()
    db.refresh(document)
    return document


@router.get("", response_model=list[TaskDocumentResponse])
def list_documents(task_id: UUID, user: CurrentUser, db: DbSession):
    owned_task(task_id, user, db)
    return list(db.scalars(select(TaskDocument).where(TaskDocument.task_id == task_id).order_by(TaskDocument.created_at.desc())))
