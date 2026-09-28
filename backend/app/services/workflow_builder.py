from __future__ import annotations

from app.services.pipeline import AGENTS

SYSTEM_WORKFLOW_AGENTS = {"orchestrator"}


class WorkflowValidationError(ValueError):
    pass


def validate_workflow(nodes: list[dict], edges: list[dict]) -> None:
    node_ids = [str(node.get("id") or "") for node in nodes]
    if len(node_ids) != len(set(node_ids)):
        raise WorkflowValidationError("Workflow node IDs must be unique.")
    catalog = {str(node["id"]): node for node in nodes}
    starts = [node for node in nodes if node.get("type") == "start"]
    ends = [node for node in nodes if node.get("type") == "end"]
    if len(starts) != 1 or len(ends) != 1:
        raise WorkflowValidationError("A workflow requires exactly one Start node and one End node.")
    if not any(node.get("type") == "agent" for node in nodes):
        raise WorkflowValidationError("A workflow requires at least one agent node.")
    for node in nodes:
        if node.get("type") != "agent":
            continue
        agent_id = node.get("agent_id")
        if agent_id not in AGENTS:
            raise WorkflowValidationError(f"Unknown OrchestAI agent: {agent_id or 'missing'}.")
        if agent_id in SYSTEM_WORKFLOW_AGENTS:
            raise WorkflowValidationError("The Orchestrator is managed automatically and cannot be added as a workflow node.")
    pairs = [(str(edge.get("source") or ""), str(edge.get("target") or "")) for edge in edges]
    if len(pairs) != len(set(pairs)):
        raise WorkflowValidationError("Duplicate workflow connections are not allowed.")
    for source, target in pairs:
        if source not in catalog or target not in catalog:
            raise WorkflowValidationError("Every connection must reference existing nodes.")
        if source == target:
            raise WorkflowValidationError("A node cannot connect to itself.")
        if catalog[source].get("type") == "end":
            raise WorkflowValidationError("The End node cannot have outgoing connections.")
        if catalog[target].get("type") == "start":
            raise WorkflowValidationError("The Start node cannot have incoming connections.")
    outgoing: dict[str, list[str]] = {node_id: [] for node_id in catalog}
    reverse: dict[str, list[str]] = {node_id: [] for node_id in catalog}
    for source, target in pairs:
        outgoing[source].append(target)
        reverse[target].append(source)

    def reachable(origin: str, graph: dict[str, list[str]]) -> set[str]:
        visited: set[str] = set()
        stack = [origin]
        while stack:
            current = stack.pop()
            if current in visited:
                continue
            visited.add(current)
            stack.extend(graph[current])
        return visited

    start_id, end_id = str(starts[0]["id"]), str(ends[0]["id"])
    if reachable(start_id, outgoing) != set(catalog):
        raise WorkflowValidationError("Every node must be reachable from Start.")
    if reachable(end_id, reverse) != set(catalog):
        raise WorkflowValidationError("Every node must lead to End.")
    visiting: set[str] = set()
    visited: set[str] = set()

    def visit(node_id: str) -> None:
        if node_id in visiting:
            raise WorkflowValidationError("Workflow cycles are not supported in the current builder.")
        if node_id in visited:
            return
        visiting.add(node_id)
        for target in outgoing[node_id]:
            visit(target)
        visiting.remove(node_id)
        visited.add(node_id)

    visit(start_id)
