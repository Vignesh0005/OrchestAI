from fastapi.testclient import TestClient

from app.database import Base, engine
from app.main import app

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


def test_document_upload_rejects_unsupported_activity_and_type() -> None:
    software = create_task("software-development")
    rejected_activity = client.post(f"/api/tasks/{software['id']}/documents", files={"file": ("brief.txt", b"content", "text/plain")})
    assert rejected_activity.status_code == 409
    research = create_task()
    rejected_type = client.post(f"/api/tasks/{research['id']}/documents", files={"file": ("script.exe", b"content", "application/octet-stream")})
    assert rejected_type.status_code == 415
