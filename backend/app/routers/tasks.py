from datetime import datetime, timezone
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import case, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import ExecutionPlan, Task, User, WorkflowDefinition
from app.routers.auth import require_current_user
from app.schemas import TaskCreateRequest, TaskResponse
from app.services.workflow_builder import WorkflowValidationError
from app.services.workflow_compiler import compile_workflow


router = APIRouter(prefix="/api/tasks", tags=["tasks"])
DbSession = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(require_current_user)]
priority_order = case(
    (Task.priority == "high", 3),
    (Task.priority == "medium", 2),
    else_=1,
)


def _title(prompt: str) -> str:
    compact = " ".join(prompt.split())
    return compact if len(compact) <= 117 else f"{compact[:117].rstrip()}…"


def _queue_positions(db: Session) -> dict[UUID, int]:
    queued_ids = db.scalars(
        select(Task.id)
        .join(ExecutionPlan, ExecutionPlan.task_id == Task.id)
        .where(Task.status == "queued")
        .where(ExecutionPlan.status == "approved")
        .order_by(priority_order.desc(), Task.created_at.asc(), Task.id.asc())
    ).all()
    return {task_id: index + 1 for index, task_id in enumerate(queued_ids)}


def _response(task: Task, positions: dict[UUID, int]) -> TaskResponse:
    result = TaskResponse.model_validate(task)
    result.queue_position = positions.get(task.id)
    return result


@router.post("", response_model=TaskResponse, status_code=status.HTTP_201_CREATED)
def create_task(request: TaskCreateRequest, user: CurrentUser, db: DbSession) -> TaskResponse:
    compiled = None
    workflow = None
    if request.activity_id == "custom-workflow":
        if request.workflow_id is None:
            raise HTTPException(status_code=422, detail="Select a published workflow.")
        workflow = db.get(WorkflowDefinition, request.workflow_id)
        if workflow is None:
            raise HTTPException(status_code=404, detail="Workflow not found.")
        if workflow.user_id != user.id:
            raise HTTPException(status_code=403, detail="You cannot run another user's workflow.")
        try:
            compiled = compile_workflow(workflow, expected_version=workflow.version)
        except WorkflowValidationError as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
    if request.agent_selection == "manual" and not request.selected_agents:
        raise HTTPException(status_code=422, detail="Select at least one agent for manual selection.")
    task = Task(
        user_id=user.id,
        title=_title(request.prompt),
        prompt=request.prompt.strip(),
        activity_id=request.activity_id,
        priority=request.priority,
        agent_selection=request.agent_selection,
        selected_agents=request.selected_agents if request.agent_selection == "manual" else None,
        status="queued",
        workflow_definition_id=workflow.id if workflow else None,
        workflow_version=workflow.version if workflow else None,
        workflow_snapshot=compiled.snapshot if compiled else None,
        workflow_warnings=compiled.warnings if compiled else None,
    )
    try:
        db.add(task)
        db.flush()
        if compiled:
            db.add(ExecutionPlan(task_id=task.id, steps=compiled.steps, status="approved", approved_at=datetime.now(timezone.utc)))
        db.commit()
        db.refresh(task)
        return _response(task, _queue_positions(db))
    except SQLAlchemyError as error:
        db.rollback()
        raise HTTPException(status_code=503, detail="The task queue is unavailable.") from error


@router.get("", response_model=list[TaskResponse])
def list_tasks(user: CurrentUser, db: DbSession) -> list[TaskResponse]:
    try:
        tasks = db.scalars(
            select(Task).where(Task.user_id == user.id).order_by(Task.created_at.desc())
        ).all()
        positions = _queue_positions(db)
        return [_response(task, positions) for task in tasks]
    except SQLAlchemyError as error:
        raise HTTPException(status_code=503, detail="The task queue is unavailable.") from error


@router.get("/{task_id}", response_model=TaskResponse)
def get_task(task_id: UUID, user: CurrentUser, db: DbSession) -> TaskResponse:
    task = db.scalar(select(Task).where(Task.id == task_id, Task.user_id == user.id))
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found.")
    return _response(task, _queue_positions(db))


@router.post("/{task_id}/cancel", response_model=TaskResponse)
def cancel_task(task_id: UUID, user: CurrentUser, db: DbSession) -> TaskResponse:
    task = db.scalar(select(Task).where(Task.id == task_id, Task.user_id == user.id))
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found.")
    if task.status != "queued":
        raise HTTPException(status_code=409, detail="Only queued tasks can be cancelled at this stage.")
    task.status = "cancelled"
    try:
        db.commit()
        db.refresh(task)
        return _response(task, _queue_positions(db))
    except SQLAlchemyError as error:
        db.rollback()
        raise HTTPException(status_code=503, detail="The task queue is unavailable.") from error
