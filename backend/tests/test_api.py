from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


def test_health() -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == "OrchestAI API"


def test_activity_catalog() -> None:
    response = client.get("/api/activities")
    assert response.status_code == 200
    activities = response.json()
    assert [activity["id"] for activity in activities] == [
        "research-report",
        "software-development",
        "planning-strategy",
    ]
