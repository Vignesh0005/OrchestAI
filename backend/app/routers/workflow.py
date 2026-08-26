from datetime import datetime, timezone
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import ClarificationQuestion, ExecutionPlan, Task, User
from app.routers.auth import require_current_user
from app.schemas import (
    ClarificationAnswer, ClarificationCreate, ClarificationResponse,
    ExecutionPlanApproval, ExecutionPlanResponse, ExecutionPlanUpsert,
)
from app.services.pipeline import AGENTS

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
        task.status = "queued"
    db.commit()
    db.refresh(question)
    return question


@router.get("/plan", response_model=ExecutionPlanResponse)
def get_plan(task_id: UUID, user: CurrentUser, db: DbSession):
    owned_task(task_id, user, db)
    plan = db.scalar(select(ExecutionPlan).where(ExecutionPlan.task_id == task_id))
    if plan is None:
        raise HTTPException(status_code=404, detail="Execution plan not found.")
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
