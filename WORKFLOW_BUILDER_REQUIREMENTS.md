# Workflow Builder — Requirements Specification

## Objective

Provide a separate, advanced-user workspace for creating reusable multi-agent workflows while preserving OrchestAI's safety, persistence, ownership, and auditability rules.

## MVP scope

The first release supports user-owned, sequential workflows assembled from OrchestAI's registered specialist agents.

### Functional requirements

1. A signed-in user can open **Workflow Builder** from the sidebar.
2. A user can create, rename, describe, list, edit, and delete workflow definitions.
3. Every workflow contains exactly one Start node and one End node.
4. A user can add registered OrchestAI agents between Start and End.
5. A user can reorder or remove agent nodes.
6. The application persists nodes, connections, version, lifecycle status, and ownership in PostgreSQL.
7. The backend validates the graph before saving or publishing it.
8. Invalid graphs return clear validation errors and are never published.
9. Users can access only their own workflows.
10. A workflow can be saved as a draft or published for later task execution integration.

### Graph rules

- Node IDs must be unique.
- Node types are `start`, `agent`, `approval`, and `end`.
- Exactly one Start and End node are required.
- Every edge must reference existing nodes.
- Duplicate edges and self-edges are rejected.
- Start cannot have incoming edges; End cannot have outgoing edges.
- All nodes must be reachable from Start and able to reach End.
- Cycles are rejected in the MVP. Retry loops will require explicit bounded semantics later.
- Agent nodes must reference an agent registered by OrchestAI.
- Workflows are limited to 30 nodes and 60 edges.

### Non-functional requirements

- Authentication and owner checks are mandatory on every endpoint.
- Definitions must survive backend restarts.
- Validation must be deterministic and independent of an LLM.
- User-entered instructions are stored as configuration, not executed during editing.
- The builder must work in light/dark modes and narrow layouts.

## Explicitly deferred

- Arbitrary canvas positioning and free-form edge drawing
- Conditional branches, parallel splits, merges, and bounded retry nodes
- Custom external tools and credentials
- Executing custom graphs through the task queue
- Template sharing, importing, exporting, and organization-wide libraries
- Collaborative editing and version rollback

These are deferred so the persisted graph and validation contract can stabilize before custom execution is enabled.
