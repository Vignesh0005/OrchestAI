# Workflow Builder — Technical Design

## Architecture

The Workflow Builder is separate from fixed activities. It stores reusable definitions; the existing Workflow Orchestrator continues to execute tested activity pipelines.

```text
Workflow Builder UI
        ↓
Workflow Definition API
        ↓
Deterministic Graph Validator
        ↓
PostgreSQL workflow_definitions
```

## Persistence

`workflow_definitions` contains:

- `id`, `user_id`
- `name`, `description`
- `nodes` JSON
- `edges` JSON
- `status` (`draft` or `published`)
- `version`
- `created_at`, `updated_at`

Nodes use this contract:

```json
{
  "id": "research-1",
  "type": "agent",
  "agent_id": "research",
  "label": "Research Agent",
  "config": {"instructions": "Focus on primary sources."}
}
```

Edges use `{ "source": "node-id", "target": "node-id" }`.

## API

- `GET /api/workflows` — list owned workflows
- `POST /api/workflows` — create and validate
- `GET /api/workflows/{id}` — read one owned workflow
- `PUT /api/workflows/{id}` — replace and increment version
- `DELETE /api/workflows/{id}` — delete one owned workflow

## Frontend MVP

The page presents a deterministic vertical graph rather than a free-form canvas:

1. Start node
2. Ordered agent cards
3. End node

Connections are derived from ordering. Users select an agent, add it, move nodes up/down, edit instructions, choose draft/published, and save. This produces the same graph contract a future canvas can edit without a database migration.

## Execution boundary

Publishing means “validated and ready for future execution integration,” not “currently executable.” A later phase will compile the graph into an `ExecutionPlan`, enforce mandatory gates, and submit it to the current priority queue. Keeping this boundary explicit prevents a visual editor from bypassing provenance, approvals, or quality gates.
