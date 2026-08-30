from __future__ import annotations

import asyncio
import logging
from uuid import UUID

from sqlalchemy import case, select

from app.database import SessionLocal
from app.models import ExecutionPlan, Task, TaskRun
from app.services.execution import execute_task

logger = logging.getLogger(__name__)
execution_lock = asyncio.Lock()
priority_order = case((Task.priority == "high", 3), (Task.priority == "medium", 2), else_=1)


async def run_guarded(task_id: UUID, run_id: UUID, resume_from: int = 1, previous_run_id: UUID | None = None) -> None:
    async with execution_lock:
        await execute_task(task_id, run_id, resume_from, previous_run_id)


def claim_next_approved_task() -> tuple[UUID, UUID] | None:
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
        run = TaskRun(task_id=task.id, status="pending")
        task.status = "running"
        db.add(run)
        db.commit()
        db.refresh(run)
        return task.id, run.id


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
