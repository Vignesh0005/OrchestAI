from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.services.workflow_builder import WorkflowValidationError
from app.services.workflow_compiler import compile_workflow


def definition(*, version=2, status="published", agent="research"):
    return SimpleNamespace(
        id=uuid4(), name="Pinned workflow", version=version, status=status,
        nodes=[
            {"id": "start", "type": "start", "label": "Start", "config": {}},
            {"id": "a", "type": "agent", "agent_id": agent, "label": "Research", "config": {"instructions": "Use primary sources only."}},
            {"id": "approval", "type": "approval", "label": "Human review", "config": {"instructions": "Confirm scope."}},
            {"id": "b", "type": "agent", "agent_id": "report", "label": "Report", "config": {}},
            {"id": "end", "type": "end", "label": "End", "config": {}},
        ],
        edges=[
            {"source": "start", "target": "a"}, {"source": "a", "target": "approval"},
            {"source": "approval", "target": "b"}, {"source": "b", "target": "end"},
        ],
    )


def test_compiler_is_ordered_deterministic_and_version_pinned():
    workflow = definition()
    first = compile_workflow(workflow, expected_version=2)
    second = compile_workflow(workflow, expected_version=2)
    assert first.steps == second.steps
    assert [step["agent_id"] for step in first.steps] == ["research", "user-approval", "report"]
    assert first.steps[0]["instructions"] == "Use primary sources only."
    assert first.steps[1]["node_type"] == "approval"
    assert first.snapshot["version"] == 2
    workflow.version = 3
    with pytest.raises(WorkflowValidationError, match="version"):
        compile_workflow(workflow, expected_version=2)


def test_compiler_rejects_draft_and_non_sequential_graph():
    with pytest.raises(WorkflowValidationError, match="published"):
        compile_workflow(definition(status="draft"))
    workflow = definition()
    workflow.edges.append({"source": "a", "target": "b"})
    with pytest.raises(WorkflowValidationError, match="sequential"):
        compile_workflow(workflow)


@pytest.mark.parametrize("agent", ["verification", "citation-sourcing"])
def test_compiler_records_gate_and_hook_warnings(agent):
    compiled = compile_workflow(definition(agent=agent))
    assert compiled.warnings[0]["agent_id"] == agent
    assert compiled.snapshot["warnings"] == compiled.warnings
