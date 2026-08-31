from fastapi.testclient import TestClient

from app.database import Base, engine
from app.main import app


client = TestClient(app)


def setup_module() -> None:
    Base.metadata.create_all(bind=engine)
    client.post(
        "/api/auth/signup",
        json={"full_name": "Queue User", "email": "queue@example.com", "password": "safe-password-123"},
    )


def teardown_module() -> None:
    Base.metadata.drop_all(bind=engine)


def test_priority_queue_and_cancellation() -> None:
    low = client.post(
        "/api/tasks",
        json={"prompt": "Create a detailed low priority research report.", "activity_id": "research-report", "priority": "low", "agent_selection": "automatic"},
    )
    assert low.status_code == 201
    assert low.json()["queue_position"] is None

    high = client.post(
        "/api/tasks",
        json={"prompt": "Create a detailed high priority software plan.", "activity_id": "software-development", "priority": "high", "agent_selection": "manual", "selected_agents": ["planning", "coding"]},
    )
    assert high.status_code == 201
    assert high.json()["activity_id"] == "software-development"
    assert high.json()["queue_position"] is None

    for task in (low.json(), high.json()):
        plan = client.put(
            f"/api/tasks/{task['id']}/plan",
            json={"steps": [{"agent_id": "report", "title": "Report", "description": "Produce the final result."}]},
        )
        assert plan.status_code == 200
        approved = client.post(f"/api/tasks/{task['id']}/plan/approve", json={"approved": True})
        assert approved.status_code == 200

    tasks = client.get("/api/tasks")
    assert tasks.status_code == 200
    positions = {task["id"]: task["queue_position"] for task in tasks.json()}
    assert positions[high.json()["id"]] == 1
    assert positions[low.json()["id"]] == 2

    cancelled = client.post(f"/api/tasks/{high.json()['id']}/cancel")
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"
    remaining = client.get(f"/api/tasks/{low.json()['id']}")
    assert remaining.json()["queue_position"] == 1


def test_manual_agent_selection_is_required() -> None:
    response = client.post(
        "/api/tasks",
        json={"prompt": "Create a valid task with no manually selected agents.", "activity_id": "planning-strategy", "priority": "medium", "agent_selection": "manual", "selected_agents": []},
    )
    assert response.status_code == 422


def test_clarification_and_coding_agents_are_accepted() -> None:
    response = client.post(
        "/api/tasks",
        json={
            "prompt": "Clarify the requirements and implement a software feature safely.",
            "activity_id": "software-development",
            "priority": "medium",
            "agent_selection": "manual",
            "selected_agents": ["clarification", "planning", "coding", "evaluation"],
        },
    )
    assert response.status_code == 201
    assert response.json()["selected_agents"] == ["clarification", "planning", "coding", "evaluation"]


def test_invalid_activity_is_rejected() -> None:
    response = client.post(
        "/api/tasks",
        json={
            "prompt": "Create a task for an activity that does not exist.",
            "activity_id": "unknown-activity",
            "priority": "medium",
            "agent_selection": "automatic",
        },
    )
    assert response.status_code == 422
