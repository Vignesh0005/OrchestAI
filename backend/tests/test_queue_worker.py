from sqlalchemy import select

from app.database import Base, SessionLocal, engine
from app.models import ExecutionPlan, Task, TaskRun, User
from app.services.queue_worker import claim_next_approved_task


def setup_module() -> None:
    Base.metadata.create_all(bind=engine)


def teardown_module() -> None:
    Base.metadata.drop_all(bind=engine)


def test_worker_claims_high_priority_approved_task_first() -> None:
    with SessionLocal() as db:
        user = User(full_name="Queue Worker", email="queue-worker@example.com", password_hash="unused")
        db.add(user)
        db.flush()
        tasks = []
        for priority in ("low", "high", "medium"):
            task = Task(user_id=user.id, title=priority, prompt="A sufficiently detailed queued task request.", activity_id="research-report", priority=priority, status="queued")
            db.add(task)
            db.flush()
            db.add(ExecutionPlan(task_id=task.id, steps=[{"agent_id": "report", "title": "Report", "description": "Finish"}], status="approved"))
            tasks.append(task)
        high_id = tasks[1].id
        db.commit()
    claimed = claim_next_approved_task()
    assert claimed is not None and claimed[0] == high_id
    with SessionLocal() as db:
        run = db.get(TaskRun, claimed[1])
        run.status = "failed"
        db.commit()
