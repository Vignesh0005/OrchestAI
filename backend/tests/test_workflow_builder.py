from fastapi.testclient import TestClient

from app.database import Base, SessionLocal, engine
from app.main import app
from app.models import ExecutionPlan, User, WorkflowDefinition
from app.services.workflow_builder import WorkflowValidationError, validate_workflow


client = TestClient(app)


def setup_module() -> None:
    Base.metadata.create_all(bind=engine)
    client.post("/api/auth/signup", json={"full_name": "Workflow Builder", "email": "builder@example.com", "password": "safe-password-123"})


def teardown_module() -> None:
    Base.metadata.drop_all(bind=engine)


def payload(status: str = "draft") -> dict:
    return {
        "name": "Evidence report workflow",
        "description": "Research, verify, and report.",
        "status": status,
        "nodes": [
            {"id": "start", "type": "start", "label": "Start", "agent_id": None, "config": {}},
            {"id": "research-1", "type": "agent", "label": "Research", "agent_id": "research", "config": {"instructions": "Use primary sources."}},
            {"id": "approval-1", "type": "approval", "label": "User approval", "agent_id": None, "config": {}},
            {"id": "report-1", "type": "agent", "label": "Report", "agent_id": "report", "config": {}},
            {"id": "end", "type": "end", "label": "End", "agent_id": None, "config": {}},
        ],
        "edges": [
            {"source": "start", "target": "research-1"},
            {"source": "research-1", "target": "approval-1"},
            {"source": "approval-1", "target": "report-1"},
            {"source": "report-1", "target": "end"},
        ],
    }


def test_workflow_definition_crud_and_versioning() -> None:
    created = client.post("/api/workflows", json=payload())
    assert created.status_code == 201
    workflow = created.json()
    assert workflow["version"] == 1
    assert workflow["status"] == "draft"
    assert len(client.get("/api/workflows").json()) == 1
    updated_payload = payload("published")
    updated_payload["description"] = "Published workflow."
    updated = client.put(f"/api/workflows/{workflow['id']}", json=updated_payload)
    assert updated.status_code == 200
    assert updated.json()["version"] == 2
    assert updated.json()["status"] == "published"
    assert client.delete(f"/api/workflows/{workflow['id']}").status_code == 204
    assert client.get("/api/workflows").json() == []


def test_invalid_agent_and_cycle_are_rejected() -> None:
    invalid = payload()
    invalid["nodes"][1]["agent_id"] = "invented-agent"
    response = client.post("/api/workflows", json=invalid)
    assert response.status_code == 422
    assert "Unknown OrchestAI agent" in response.json()["detail"]
    cyclic = payload()
    cyclic["edges"].append({"source": "report-1", "target": "research-1"})
    response = client.post("/api/workflows", json=cyclic)
    assert response.status_code == 422


def test_system_orchestrator_cannot_be_added_as_a_workflow_node() -> None:
    invalid = payload()
    invalid["nodes"][1]["agent_id"] = "orchestrator"
    response = client.post("/api/workflows", json=invalid)
    assert response.status_code == 422
    assert "managed automatically" in response.json()["detail"]


def test_disconnected_graph_is_rejected() -> None:
    invalid = payload()
    invalid["edges"] = [{"source": "start", "target": "research-1"}, {"source": "report-1", "target": "end"}]
    try:
        validate_workflow(invalid["nodes"], invalid["edges"])
    except WorkflowValidationError as error:
        assert "reachable" in str(error) or "lead to End" in str(error)
    else:
        raise AssertionError("Disconnected workflows must be rejected.")


def test_published_workflow_submission_is_compiled_and_snapshotted() -> None:
    created = client.post("/api/workflows", json=payload("published"))
    assert created.status_code == 201
    workflow = created.json()
    task_response = client.post("/api/tasks", json={
        "prompt": "Research this product decision and produce a concise evidence report.",
        "activity_id": "custom-workflow", "workflow_id": workflow["id"],
        "priority": "high", "agent_selection": "automatic",
    })
    assert task_response.status_code == 201
    task = task_response.json()
    assert task["workflow_version"] == workflow["version"]
    assert task["workflow_definition_id"] == workflow["id"]
    plan = client.get(f"/api/tasks/{task['id']}/plan").json()
    assert plan["status"] == "approved"
    assert [step["agent_id"] for step in plan["steps"]] == ["research", "user-approval", "report"]
    assert plan["steps"][0]["instructions"] == "Use primary sources."


def test_another_users_workflow_cannot_be_run() -> None:
    with SessionLocal() as db:
        foreign = User(full_name="Other", email="other-workflow@example.com", password_hash="unused")
        db.add(foreign)
        db.flush()
        value = payload("published")
        workflow = WorkflowDefinition(user_id=foreign.id, name=value["name"], description="", nodes=value["nodes"], edges=value["edges"], status="published")
        db.add(workflow)
        db.commit()
        workflow_id = str(workflow.id)
    response = client.post("/api/tasks", json={
        "prompt": "Attempt to execute a workflow owned by a different user account.",
        "activity_id": "custom-workflow", "workflow_id": workflow_id,
        "priority": "medium", "agent_selection": "automatic",
    })
    assert response.status_code == 403
