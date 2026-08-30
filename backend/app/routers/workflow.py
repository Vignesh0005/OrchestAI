from datetime import datetime, timezone
import asyncio
import json
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from fastapi.responses import Response
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import SessionLocal, get_db
from app.models import AgentStepRun, ClarificationQuestion, ExecutionEvent, ExecutionPlan, Task, TaskResult, TaskRun, User
from app.routers.auth import require_current_user
from app.schemas import (
    ClarificationAnswer, ClarificationCreate, ClarificationResponse,
    ExecutionEventResponse, ExecutionPlanApproval, ExecutionPlanResponse, ExecutionPlanUpsert,
    TaskResponse, TaskResultResponse, TaskRunResponse,
)
from app.services.execution import prepare_task
from app.services.queue_worker import run_guarded
from app.services.pipeline import AGENTS
from app.services.result_exports import build_docx, build_pdf, deduplicate_claims, presentation_markdown

router = APIRouter(prefix="/api/tasks/{task_id}", tags=["workflow"])
DbSession = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(require_current_user)]


def owned_task(task_id: UUID, user: User, db: Session) -> Task:
    task = db.scalar(select(Task).where(Task.id == task_id, Task.user_id == user.id))
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found.")
    return task


@router.get("/clarifications", response_model=list[ClarificationResponse])
def list_clarifications(task_id: UUID, user: CurrentUser, db: DbSession):
    owned_task(task_id, user, db)
    return list(db.scalars(select(ClarificationQuestion).where(ClarificationQuestion.task_id == task_id).order_by(ClarificationQuestion.created_at)))


@router.post("/clarifications", response_model=ClarificationResponse, status_code=201)
def create_clarification(task_id: UUID, request: ClarificationCreate, user: CurrentUser, db: DbSession):
    task = owned_task(task_id, user, db)
    question = ClarificationQuestion(task_id=task.id, question=request.question.strip())
    task.status = "waiting_for_input"
    db.add(question)
    db.commit()
    db.refresh(question)
    return question


@router.post("/clarifications/{question_id}/answer", response_model=ClarificationResponse)
def answer_clarification(task_id: UUID, question_id: UUID, request: ClarificationAnswer, user: CurrentUser, db: DbSession):
    task = owned_task(task_id, user, db)
    question = db.scalar(select(ClarificationQuestion).where(ClarificationQuestion.id == question_id, ClarificationQuestion.task_id == task.id))
    if question is None:
        raise HTTPException(status_code=404, detail="Clarification question not found.")
    question.answer = request.answer.strip()
    question.answered_at = datetime.now(timezone.utc)
    unanswered = db.scalar(select(ClarificationQuestion.id).where(ClarificationQuestion.task_id == task.id, ClarificationQuestion.answer.is_(None), ClarificationQuestion.id != question.id))
    if unanswered is None:
        plan = db.scalar(select(ExecutionPlan).where(ExecutionPlan.task_id == task.id))
        task.status = "waiting_for_approval" if plan is not None else "queued"
    db.commit()
    db.refresh(question)
    return question


@router.get("/plan", response_model=ExecutionPlanResponse | None)
def get_plan(task_id: UUID, user: CurrentUser, db: DbSession):
    owned_task(task_id, user, db)
    plan = db.scalar(select(ExecutionPlan).where(ExecutionPlan.task_id == task_id))
    if plan is None:
        return None
    return plan


@router.put("/plan", response_model=ExecutionPlanResponse)
def upsert_plan(task_id: UUID, request: ExecutionPlanUpsert, user: CurrentUser, db: DbSession):
    task = owned_task(task_id, user, db)
    steps = [step.model_dump() for step in request.steps]
    invalid = [step["agent_id"] for step in steps if step["agent_id"] not in AGENTS]
    if invalid:
        raise HTTPException(status_code=422, detail=f"Unknown agent: {invalid[0]}")
    plan = db.scalar(select(ExecutionPlan).where(ExecutionPlan.task_id == task.id))
    if plan is None:
        plan = ExecutionPlan(task_id=task.id, steps=steps)
        db.add(plan)
    else:
        plan.steps = steps
        plan.status = "draft"
        plan.approved_at = None
    task.status = "waiting_for_approval"
    db.commit()
    db.refresh(plan)
    return plan


@router.post("/plan/approve", response_model=ExecutionPlanResponse)
def approve_plan(task_id: UUID, request: ExecutionPlanApproval, user: CurrentUser, db: DbSession):
    task = owned_task(task_id, user, db)
    plan = db.scalar(select(ExecutionPlan).where(ExecutionPlan.task_id == task.id))
    if plan is None:
        raise HTTPException(status_code=404, detail="Execution plan not found.")
    if request.edited_steps is not None:
        steps = [step.model_dump() for step in request.edited_steps]
        if any(step["agent_id"] not in AGENTS for step in steps):
            raise HTTPException(status_code=422, detail="The edited plan contains an unknown agent.")
        plan.steps = steps
    plan.status = "approved" if request.approved else "rejected"
    plan.approved_at = datetime.now(timezone.utc) if request.approved else None
    task.status = "queued" if request.approved else "waiting_for_approval"
    db.commit()
    db.refresh(plan)
    return plan


@router.post("/prepare", response_model=TaskResponse, status_code=status.HTTP_202_ACCEPTED)
def prepare(task_id: UUID, background_tasks: BackgroundTasks, user: CurrentUser, db: DbSession):
    task = owned_task(task_id, user, db)
    if task.status not in {"queued", "failed"}:
        raise HTTPException(status_code=409, detail="This task cannot be prepared in its current state.")
    task.status = "planning"
    db.commit()
    db.refresh(task)
    background_tasks.add_task(prepare_task, task.id)
    return task


@router.post("/execute", response_model=TaskRunResponse, status_code=status.HTTP_202_ACCEPTED)
def execute(task_id: UUID, background_tasks: BackgroundTasks, user: CurrentUser, db: DbSession):
    task = owned_task(task_id, user, db)
    plan = db.scalar(select(ExecutionPlan).where(ExecutionPlan.task_id == task.id))
    if plan is None or plan.status != "approved":
        raise HTTPException(status_code=409, detail="Approve the execution plan before running this task.")
    active = db.scalar(select(TaskRun).where(TaskRun.task_id == task.id, TaskRun.status.in_(["pending", "running"])))
    if active is not None:
        return _run_response(active, db)
    run = TaskRun(task_id=task.id, status="pending")
    task.status = "running"
    db.add(run)
    db.commit()
    db.refresh(run)
    background_tasks.add_task(run_guarded, task.id, run.id)
    return _run_response(run, db)


@router.post("/retry", response_model=TaskRunResponse, status_code=status.HTTP_202_ACCEPTED)
def retry_failed_step(task_id: UUID, background_tasks: BackgroundTasks, user: CurrentUser, db: DbSession):
    task = owned_task(task_id, user, db)
    previous = db.scalar(select(TaskRun).where(TaskRun.task_id == task.id, TaskRun.status == "failed").order_by(TaskRun.created_at.desc()))
    if previous is None:
        raise HTTPException(status_code=409, detail="This task has no failed run to resume.")
    failed_step = db.scalar(select(AgentStepRun).where(AgentStepRun.run_id == previous.id, AgentStepRun.status == "failed").order_by(AgentStepRun.position.desc()))
    if failed_step is None:
        raise HTTPException(status_code=409, detail="The failed agent step could not be identified.")
    active = db.scalar(select(TaskRun).where(TaskRun.task_id == task.id, TaskRun.status.in_(["pending", "running"])))
    if active is not None:
        return _run_response(active, db)
    run = TaskRun(task_id=task.id, status="pending", current_step=max(failed_step.position - 1, 0))
    task.status = "running"
    db.add(run)
    db.commit()
    db.refresh(run)
    background_tasks.add_task(run_guarded, task.id, run.id, failed_step.position, previous.id)
    return _run_response(run, db)


def _run_response(run: TaskRun, db: Session) -> TaskRunResponse:
    response = TaskRunResponse.model_validate(run)
    response.steps = list(db.scalars(select(AgentStepRun).where(AgentStepRun.run_id == run.id).order_by(AgentStepRun.position, AgentStepRun.attempt)))
    return response


@router.get("/run", response_model=TaskRunResponse | None)
def latest_run(task_id: UUID, user: CurrentUser, db: DbSession):
    task = owned_task(task_id, user, db)
    run = db.scalar(select(TaskRun).where(TaskRun.task_id == task.id).order_by(TaskRun.created_at.desc()))
    if run is None:
        return None
    return _run_response(run, db)


@router.get("/events", response_model=list[ExecutionEventResponse])
def events(task_id: UUID, user: CurrentUser, db: DbSession):
    task = owned_task(task_id, user, db)
    run = db.scalar(select(TaskRun).where(TaskRun.task_id == task.id).order_by(TaskRun.created_at.desc()))
    if run is None:
        return []
    return list(db.scalars(select(ExecutionEvent).where(ExecutionEvent.run_id == run.id).order_by(ExecutionEvent.created_at)))


@router.get("/events/stream")
async def event_stream(task_id: UUID, user: CurrentUser, db: DbSession):
    task = owned_task(task_id, user, db)
    owner_id = task.user_id

    async def generate():
        last_event_id: UUID | None = None
        while True:
            with SessionLocal() as stream_db:
                owned = stream_db.scalar(select(Task.id).where(Task.id == task_id, Task.user_id == owner_id))
                if owned is None:
                    yield "event: error\ndata: {\"detail\":\"Task unavailable\"}\n\n"
                    return
                run = stream_db.scalar(select(TaskRun).where(TaskRun.task_id == task_id).order_by(TaskRun.created_at.desc()))
                if run is None:
                    yield "event: heartbeat\ndata: {}\n\n"
                else:
                    query = select(ExecutionEvent).where(ExecutionEvent.run_id == run.id).order_by(ExecutionEvent.created_at, ExecutionEvent.id)
                    pending = list(stream_db.scalars(query))
                    if last_event_id is not None:
                        ids = [event.id for event in pending]
                        pending = pending[ids.index(last_event_id) + 1:] if last_event_id in ids else pending
                    for event in pending:
                        last_event_id = event.id
                        payload = {"id": str(event.id), "type": event.event_type, "payload": event.payload, "run_status": run.status}
                        yield f"id: {event.id}\nevent: workflow\ndata: {json.dumps(payload)}\n\n"
                    if run.status in {"completed", "failed", "cancelled"}:
                        yield f"event: terminal\ndata: {json.dumps({'run_status': run.status})}\n\n"
                        return
            await asyncio.sleep(0.8)

    return StreamingResponse(generate(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.post("/run/cancel", response_model=TaskResponse)
def cancel_running_task(task_id: UUID, user: CurrentUser, db: DbSession):
    task = owned_task(task_id, user, db)
    run = db.scalar(select(TaskRun).where(TaskRun.task_id == task.id, TaskRun.status.in_(["pending", "running"])).order_by(TaskRun.created_at.desc()))
    if run is None:
        raise HTTPException(status_code=409, detail="This task has no active workflow to cancel.")
    task.status = "cancelled"
    db.add(ExecutionEvent(run_id=run.id, event_type="cancellation_requested", payload={"message": "Cancellation will take effect after the current model request finishes."}))
    db.commit()
    db.refresh(task)
    return task


@router.get("/result", response_model=TaskResultResponse | None)
def result(task_id: UUID, user: CurrentUser, db: DbSession):
    task = owned_task(task_id, user, db)
    task_result = db.scalar(select(TaskResult).where(TaskResult.task_id == task.id))
    if task_result is None:
        return None
    response = TaskResultResponse.model_validate(task_result)
    response.content = presentation_markdown(response.content)
    if response.structured_output and response.structured_output.get("claims"):
        response.structured_output["claims"] = deduplicate_claims(response.structured_output["claims"])
    return response


def _export_result(task_id: UUID, user: User, db: Session, format_name: str) -> Response:
    task = owned_task(task_id, user, db)
    task_result = db.scalar(select(TaskResult).where(TaskResult.task_id == task.id))
    if task_result is None:
        raise HTTPException(status_code=404, detail="Task result not found.")
    builder = build_pdf if format_name == "pdf" else build_docx
    filename, content = builder(task.title, task_result.content, task_result.structured_output)
    media_type = "application/pdf" if format_name == "pdf" else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    return Response(content=content, media_type=media_type, headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@router.get("/result.pdf")
def result_pdf(task_id: UUID, user: CurrentUser, db: DbSession):
    return _export_result(task_id, user, db, "pdf")


@router.get("/result.docx")
def result_docx(task_id: UUID, user: CurrentUser, db: DbSession):
    return _export_result(task_id, user, db, "docx")
