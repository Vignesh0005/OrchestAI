from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import case, select

from app.database import SessionLocal
from app.models import ClarificationQuestion, ExecutionPlan, Task, TaskRun
from app.services.execution import execute_task

logger = logging.getLogger(__name__)
execution_lock = asyncio.Lock()
priority_order = case((Task.priority == "high", 3), (Task.priority == "medium", 2), else_=1)


async def run_guarded(task_id: UUID, run_id: UUID, resume_from: int = 1, previous_run_id: UUID | None = None) -> None:
    async with execution_lock:
        await execute_task(task_id, run_id, resume_from, previous_run_id)


def claim_next_approved_task() -> tuple[UUID, UUID, int, UUID | None] | None:
    with SessionLocal() as db:
        task = db.scalar(
            select(Task).join(ExecutionPlan, ExecutionPlan.task_id == Task.id).where(
                Task.status == "queued", ExecutionPlan.status == "approved"
            ).order_by(priority_order.desc(), Task.created_at.asc(), Task.id.asc()).with_for_update(skip_locked=True)
        )
        if task is None:
            return None
        active = db.scalar(select(TaskRun.id).where(TaskRun.status.in_(["pending", "running"])).limit(1))
        if active is not None:
            return None
        checkpoint = db.scalar(select(ClarificationQuestion).where(
            ClarificationQuestion.task_id == task.id,
            ClarificationQuestion.kind == "user_approval",
            ClarificationQuestion.decision == "approve",
            ClarificationQuestion.resumed_at.is_(None),
        ).order_by(ClarificationQuestion.created_at.desc()))
        resume_from = (checkpoint.step_position or 0) + 1 if checkpoint else 1
        previous_run_id = checkpoint.run_id if checkpoint else None
        run = TaskRun(task_id=task.id, status="pending", current_step=max(resume_from - 1, 0), workflow_snapshot=task.workflow_snapshot)
        if checkpoint:
            checkpoint.resumed_at = datetime.now(timezone.utc)
        task.status = "running"
        db.add(run)
        db.commit()
        db.refresh(run)
        return task.id, run.id, resume_from, previous_run_id


async def automatic_queue_worker(stop_event: asyncio.Event) -> None:
    while not stop_event.is_set():
        try:
            claimed = claim_next_approved_task()
            if claimed:
                await run_guarded(*claimed)
                continue
        except Exception:
            logger.exception("Automatic queue worker iteration failed.")
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=1.0)
        except TimeoutError:
            pass
