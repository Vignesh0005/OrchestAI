"""Run a persistent live-model smoke check for one OrchestAI activity."""

import argparse
import asyncio
import json
from datetime import datetime, timezone

from sqlalchemy import select

from app.database import SessionLocal
from app.models import ExecutionPlan, Task, TaskResult, TaskRun, User
from app.services.execution import _default_steps, execute_task


CHAINS = {
    "research-report": ["clarification", "research", "verification", "report"],
    "planning-strategy": ["clarification", "research", "risk-constraint", "prioritization-decision", "roadmap"],
    "software-development": ["clarification", "design", "coding", "testing", "code-review", "report"],
}

PROMPTS = {
    "research-report": "Compare local and cloud LLM inference for a small team. Use current sources, identify trade-offs, and report only supported conclusions.",
    "planning-strategy": "Create a concise three-month launch strategy for a small AI study tool with a three-person team and a fixed 10000 USD budget. Include evidence-backed risks and milestones.",
    "software-development": "Design a small FastAPI health endpoint, provide the implementation, propose tests without claiming they ran, review it, and document how to verify it.",
}


async def run(activity: str) -> None:
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == "live-check@orchestai.local"))
        if user is None:
            user = User(full_name="OrchestAI Live Check", email="live-check@orchestai.local", password_hash="disabled")
            db.add(user)
            db.flush()
        task = Task(
            user_id=user.id,
            title=f"Live check: {activity} {datetime.now(timezone.utc).isoformat()}",
            prompt=PROMPTS[activity],
            activity_id=activity,
            priority="medium",
            agent_selection="manual",
            selected_agents=CHAINS[activity],
            status="queued",
        )
        db.add(task)
        db.flush()
        plan = ExecutionPlan(task_id=task.id, steps=_default_steps(task), status="approved", approved_at=datetime.now(timezone.utc))
        run_record = TaskRun(task_id=task.id)
        db.add_all([plan, run_record])
        db.commit()
        task_id, run_id = task.id, run_record.id

    print(json.dumps({"activity": activity, "task_id": str(task_id), "run_id": str(run_id), "status": "started"}), flush=True)
    await execute_task(task_id, run_id)

    with SessionLocal() as db:
        run_record = db.get(TaskRun, run_id)
        result = db.scalar(select(TaskResult).where(TaskResult.task_id == task_id))
        print(json.dumps({
            "activity": activity,
            "task_id": str(task_id),
            "run_id": str(run_id),
            "status": run_record.status,
            "current_step": run_record.current_step,
            "error": run_record.error,
            "result_created": result is not None,
        }), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("activity", choices=sorted(CHAINS))
    arguments = parser.parse_args()
    asyncio.run(run(arguments.activity))
