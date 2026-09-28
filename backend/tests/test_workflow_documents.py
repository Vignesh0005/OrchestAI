from fastapi.testclient import TestClient
from io import BytesIO
from sqlalchemy import select
from uuid import UUID
import zipfile

from app.database import Base, SessionLocal, engine
from app.main import app
from app.models import ExecutionEvent, GeneratedFileArtifact, Task, TaskResult, TaskRun

client = TestClient(app)


def setup_module() -> None:
    Base.metadata.create_all(bind=engine)
    client.post("/api/auth/signup", json={"full_name": "Workflow User", "email": "workflow@example.com", "password": "safe-password-123"})


def teardown_module() -> None:
    Base.metadata.drop_all(bind=engine)


def create_task(activity_id: str = "research-report") -> dict:
    response = client.post("/api/tasks", json={"prompt": "Prepare a sufficiently detailed workflow task for testing.", "activity_id": activity_id, "priority": "medium", "agent_selection": "automatic"})
    assert response.status_code == 201
    return response.json()


def test_uncreated_workflow_resources_return_null_without_errors() -> None:
    task = create_task()
    assert client.get(f"/api/tasks/{task['id']}/plan").json() is None
    assert client.get(f"/api/tasks/{task['id']}/run").json() is None
    assert client.get(f"/api/tasks/{task['id']}/result").json() is None


def test_clarification_and_plan_approval_flow() -> None:
    task = create_task()
    question = client.post(f"/api/tasks/{task['id']}/clarifications", json={"question": "Which audience should receive this report?"})
    assert question.status_code == 201
    answered = client.post(f"/api/tasks/{task['id']}/clarifications/{question.json()['id']}/answer", json={"answer": "Software engineering leaders."})
    assert answered.status_code == 200
    assert answered.json()["answer"] == "Software engineering leaders."

    plan = client.put(f"/api/tasks/{task['id']}/plan", json={"steps": [{"agent_id": "research", "title": "Collect evidence", "description": "Gather relevant sources."}]})
    assert plan.status_code == 200
    approved = client.post(f"/api/tasks/{task['id']}/plan/approve", json={"approved": True})
    assert approved.status_code == 200
    assert approved.json()["status"] == "approved"


def test_text_document_upload_is_task_owned_and_extracted() -> None:
    task = create_task("planning-strategy")
    response = client.post(f"/api/tasks/{task['id']}/documents", files={"file": ("brief.txt", b"Budget: 100000\nTimeline: six months", "text/plain")})
    assert response.status_code == 201
    assert response.json()["filename"] == "brief.txt"
    listed = client.get(f"/api/tasks/{task['id']}/documents")
    assert listed.status_code == 200
    assert len(listed.json()) == 1


def test_research_accepts_direct_image_ocr_upload(monkeypatch) -> None:
    from app.routers import documents
    task = create_task("research-report")
    monkeypatch.setattr(documents, "extract_image", lambda _: ("Visible scanned research note", {"kind": "document", "ocr_used": True, "ocr_engine": "tesseract", "ocr_average_confidence": 92.0, "ocr_low_confidence": False}))
    response = client.post(f"/api/tasks/{task['id']}/documents", files={"file": ("scan.png", b"valid-image-placeholder", "image/png")})
    assert response.status_code == 201
    assert response.json()["filename"] == "scan.png"


def test_document_upload_rejects_unsupported_activity_and_type() -> None:
    software = create_task("software-development")
    accepted_source = client.post(f"/api/tasks/{software['id']}/documents", files={"file": ("main.py", b"from helper import work", "text/x-python")})
    assert accepted_source.status_code == 201
    rejected_source_type = client.post(f"/api/tasks/{software['id']}/documents", files={"file": ("brief.txt", b"content", "text/plain")})
    assert rejected_source_type.status_code == 415
    research = create_task()
    rejected_type = client.post(f"/api/tasks/{research['id']}/documents", files={"file": ("script.exe", b"content", "application/octet-stream")})
    assert rejected_type.status_code == 415


def test_software_advisory_accepts_three_related_source_files() -> None:
    task = create_task("software-development")
    sources = {
        "models.py": b"class User:\n    pass\n",
        "service.py": b"from models import User\n\ndef create():\n    return User()\n",
        "main.py": b"from service import create\n\nprint(create())\n",
    }
    for filename, content in sources.items():
        response = client.post(f"/api/tasks/{task['id']}/documents", files={"file": (filename, content, "text/x-python")})
        assert response.status_code == 201
    listed = client.get(f"/api/tasks/{task['id']}/documents")
    assert {item["filename"] for item in listed.json()} == set(sources)
    fourth = client.post(f"/api/tasks/{task['id']}/documents", files={"file": ("extra.py", b"pass\n", "text/x-python")})
    assert fourth.status_code == 409


def test_result_exports_are_available_for_every_reporting_activity() -> None:
    for activity_id in ("research-report", "planning-strategy", "software-development"):
        task_data = create_task(activity_id)
        with SessionLocal() as db:
            task = db.scalar(select(Task).where(Task.id == UUID(task_data["id"])))
            db.add(TaskResult(task_id=task.id, content=f"# {activity_id}\n\nCompleted report.", structured_output={"sources": [], "claims": [], "datasets": []}))
            task.status = "completed"
            db.commit()
        pdf = client.get(f"/api/tasks/{task_data['id']}/result.pdf")
        word = client.get(f"/api/tasks/{task_data['id']}/result.docx")
        assert pdf.status_code == 200
        assert pdf.headers["content-type"] == "application/pdf"
        assert word.status_code == 200
        assert word.headers["content-type"] == "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def test_generated_artifacts_zip_contains_latest_files_and_manifest() -> None:
    task_data = create_task("software-development")
    with SessionLocal() as db:
        task = db.get(Task, UUID(task_data["id"]))
        run = TaskRun(task_id=task.id, status="completed")
        db.add(run); db.flush()
        for attempt, content in ((1, "VALUE = 'old'\n"), (2, "VALUE = 'final'\n")):
            db.add(GeneratedFileArtifact(
                task_id=task.id, run_id=run.id, path="src/model.py", artifact_type="source",
                language="python", content=content, sha256=str(attempt) * 64,
                generation_attempt=attempt, parse_status="passed", execution_status="executed",
                test_summary={"counts": {"passed": 1, "failed": 0, "error": 0, "skipped": 0}},
            ))
            db.flush()
        db.add(GeneratedFileArtifact(
            task_id=task.id, run_id=run.id, path="tests/test_model.py", artifact_type="test",
            language="python", content="def test_value():\n    assert True\n", sha256="a" * 64,
            generation_attempt=1, parse_status="passed", execution_status="executed", test_summary={},
        ))
        db.commit()
    response = client.get(f"/api/tasks/{task_data['id']}/artifacts.zip")
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/zip"
    with zipfile.ZipFile(BytesIO(response.content)) as bundle:
        assert {"src/model.py", "tests/test_model.py", ".orchestai/manifest.json"}.issubset(bundle.namelist())
        assert bundle.read("src/model.py").decode() == "VALUE = 'final'\n"


def test_running_workflow_can_be_cancelled() -> None:
    task_data = create_task("research-report")
    with SessionLocal() as db:
        task = db.get(Task, UUID(task_data["id"]))
        task.status = "running"
        db.add(TaskRun(task_id=task.id, status="running"))
        db.commit()
    response = client.post(f"/api/tasks/{task_data['id']}/run/cancel")
    assert response.status_code == 200
    assert response.json()["status"] == "cancelled"


def test_event_stream_emits_persisted_workflow_events() -> None:
    task_data = create_task("research-report")
    with SessionLocal() as db:
        task = db.get(Task, UUID(task_data["id"]))
        run = TaskRun(task_id=task.id, status="completed")
        db.add(run)
        db.flush()
        db.add(ExecutionEvent(run_id=run.id, event_type="step_completed", payload={"agent_id": "report"}))
        task.status = "completed"
        db.commit()
    response = client.get(f"/api/tasks/{task_data['id']}/events/stream")
    assert response.status_code == 200
    assert "event: workflow" in response.text
    assert '"type": "step_completed"' in response.text
    assert "event: terminal" in response.text
