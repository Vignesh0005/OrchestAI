from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass

from app.services.pipeline import AGENTS
from app.services.workflow_builder import WorkflowValidationError, validate_workflow


@dataclass(frozen=True)
class CompiledWorkflow:
    steps: list[dict]
    snapshot: dict
    warnings: list[dict]


def compile_workflow(definition, *, expected_version: int | None = None) -> CompiledWorkflow:
    """Compile one immutable published definition into the existing sequential plan shape."""
    status = getattr(definition, "status", None)
    version = int(getattr(definition, "version", 0))
    if status != "published":
        raise WorkflowValidationError("Only published workflows can be executed.")
    if expected_version is not None and version != expected_version:
        raise WorkflowValidationError("The requested workflow version is no longer current.")
    nodes = deepcopy(list(getattr(definition, "nodes", [])))
    edges = deepcopy(list(getattr(definition, "edges", [])))
    validate_workflow(nodes, edges)
    by_id = {str(node["id"]): node for node in nodes}
    outgoing = {node_id: [] for node_id in by_id}
    incoming = {node_id: [] for node_id in by_id}
    for edge in edges:
        source, target = str(edge["source"]), str(edge["target"])
        outgoing[source].append(target)
        incoming[target].append(source)
    for node_id, node in by_id.items():
        if node["type"] != "end" and len(outgoing[node_id]) != 1:
            raise WorkflowValidationError("Executable workflows must be a single sequential chain.")
        if node["type"] != "start" and len(incoming[node_id]) != 1:
            raise WorkflowValidationError("Executable workflows must be a single sequential chain.")
    current = next(node_id for node_id, node in by_id.items() if node["type"] == "start")
    ordered = []
    while by_id[current]["type"] != "end":
        current = outgoing[current][0]
        if by_id[current]["type"] != "end":
            ordered.append(by_id[current])
    if not any(node["type"] == "agent" for node in ordered):
        raise WorkflowValidationError("A custom workflow requires at least one agent node.")
    warnings, steps = [], []
    for node in ordered:
        config = node.get("config") or {}
        if node["type"] == "approval":
            steps.append({"agent_id": "user-approval", "title": node["label"], "description": str(config.get("description") or "User approval is required to continue."), "node_id": node["id"], "node_type": "approval", "instructions": str(config.get("instructions") or "")})
            continue
        agent_id = str(node.get("agent_id") or "")
        kind = AGENTS[agent_id].kind
        if kind in {"pipeline_hook", "quality_gate"}:
            warnings.append({"node_id": node["id"], "agent_id": agent_id, "code": "special-agent-used-sequentially", "message": f"{AGENTS[agent_id].name} is normally a {kind} but will run sequentially in this custom workflow."})
        steps.append({"agent_id": agent_id, "title": node["label"], "description": str(config.get("description") or AGENTS[agent_id].description), "node_id": node["id"], "node_type": "agent", "instructions": str(config.get("instructions") or "")})
    snapshot = {"workflow_id": str(definition.id), "name": definition.name, "version": version, "nodes": nodes, "edges": edges, "compiled_steps": deepcopy(steps), "warnings": deepcopy(warnings)}
    return CompiledWorkflow(steps=steps, snapshot=snapshot, warnings=warnings)
