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
        "data-analysis",
        "code-migration",
        "custom-workflow",
    ]
    assert activities[0]["default_agents"] == [
        "clarification", "research", "analysis", "synthesis", "citation-sourcing",
        "verification", "report",
    ]
    assert activities[1]["default_agents"] == [
            "cross-file-consistency", "clarification", "design", "coding", "implementation-compliance", "dependency-assumptions", "edge-case-enumeration",
            "testing", "code-review", "documentation-generator", "evaluation", "report",
    ]
    assert activities[2]["default_agents"] == [
        "clarification", "research", "analysis", "option-generation", "risk-constraint",
        "prioritization-decision", "roadmap",
    ]


def test_agent_catalog_exposes_execution_types() -> None:
    response = client.get("/api/agents")
    assert response.status_code == 200
    agents = {agent["id"]: agent for agent in response.json()}
    assert agents["citation-sourcing"]["execution_type"] == "pipeline_hook"
    assert agents["verification"]["execution_type"] == "quality_gate"
    assert agents["research"]["execution_type"] == "sequential_agent"
