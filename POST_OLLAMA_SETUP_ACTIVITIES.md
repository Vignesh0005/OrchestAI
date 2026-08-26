# Post-Ollama Setup Activities

This document records the work that begins after Ollama is installed, reachable from FastAPI, and has the approved model configuration available. It separates the existing foundation from the remaining runtime integration.

## Already implemented

- FastAPI health checks and Ollama model discovery.
- A non-streaming test-generation endpoint.
- PostgreSQL authentication and persistent priority task queue.
- Activity-specific pipeline definitions.
- Sequential-agent, pipeline-hook, and quality-gate execution types.
- Structured agent output contracts containing `content`, `claims`, and `sources`.
- Task-scoped source, claim-lineage, and revision database models.
- Maximum automatic revisions set to one.

These pieces do not yet execute queued tasks. The work below connects them into the real runtime.

## 1. Validate the Ollama installation

Before enabling task execution:

1. Confirm `OLLAMA_BASE_URL` points to the Ollama computer and `/api/version`, `/api/tags`, and `/api/ps` respond.
2. Verify the configured model is installed and can complete a short structured-output request.
3. Measure model load time, first-response latency, total generation time, and memory use.
4. Use one active generation at a time on the 16 GB computer. Keep total RAM usage within the agreed approximate 10–14 GB operating range and leave headroom for the operating system.
5. Test loss of connection, timeout, malformed output, and Ollama restart behavior.

Ollama must be reachable only by FastAPI. The browser must never call Ollama directly.

## 2. Finalize internal model routing

Keep model selection internal and avoid presenting users with a model catalogue.

- Select the general model for orchestration, clarification, research reasoning, analysis, verification, synthesis, planning, prioritization, roadmap, and report writing.
- Select the coding model only for Coding and code-focused review steps.
- Add an internal fallback only if it safely fits the available memory.
- Configure per-agent temperature, context size, output-token limit, and timeout.
- Do not load the general and coding models concurrently on the constrained node. Switch models between jobs when required.

Model names must remain environment configuration, not hard-coded frontend values.

## 3. Extend the Ollama client

Add a production generation interface alongside the existing connection test:

- Accept system prompt, user prompt, selected model, context and generation options.
- Support Ollama chat/generation requests with JSON-schema-constrained output where supported.
- Validate every response using the `AgentOutput` schema.
- Retry one time for invalid JSON using a schema-correction prompt; this format retry is separate from the pipeline's one substantive revision.
- Record duration, model, token counts when available, and error details.
- Add cancellation and bounded timeouts.
- Avoid logging passwords, session cookies, full private prompts, or sensitive source contents.

## 4. Build the queue worker

Create a background worker that atomically claims the next task using the existing priority and FIFO rules.

Required task lifecycle:

`queued → planning → waiting_for_input/approved → running → revising → completed`

Terminal states:

`completed`, `cancelled`, or `failed`

The worker must:

- Prevent two workers from claiming the same task.
- Run only one Ollama workload at a time for the Stage 1 computer.
- Persist the active agent, pipeline step, timestamps, attempts, and errors.
- Resume from the last safe completed step after a backend restart.
- Check cancellation between agent calls.
- Mark interrupted model calls safely instead of leaving a task permanently running.

Add database records for task runs, individual agent-step runs, outputs, and execution events. Do not store execution state only in Python memory.

## 5. Implement the Orchestrator

The Orchestrator must convert the request into a validated execution plan.

1. Load the selected activity pipeline.
2. Inspect the request for missing information.
3. Run Clarification when necessary and persist questions.
4. Resolve automatic agent selection or validate the user's manual selection.
5. Produce ordered steps, dependencies, expected outputs, and which steps may run in parallel.
6. Save the plan before execution.
7. Pause for user input or plan approval when required.

Manual mode may omit optional specialists, but it must not allow removal of mandatory safety or terminal steps. For example, Research & Report must retain provenance handling and factual verification when factual claims are produced.

## 6. Implement activity pipelines

### Research & Report

`Clarification → Research → Analysis → Verification → Synthesis → Citation/Sourcing → Report`

- Research emits source records and atomic claims.
- Analysis creates fresh derived claim IDs and links all parent claims.
- Verification marks claims `verified`, `contradicted`, or `unsupported`.
- Synthesis reconciles findings without discarding lineage.
- Citation/Sourcing runs as lifecycle hooks after claim-producing steps and updates the task-scoped provenance registry.
- Report can cite verified claims, qualify unresolved claims after the allowed revision, and must exclude contradicted claims.

Important: Ollama alone cannot perform reliable current web research. A controlled retrieval/search layer or user-provided documents must supply real sources. The model must never invent URLs or citations. Until retrieval is implemented, label this activity as knowledge-based drafting rather than live sourced research.

### Planning & Strategy

`Clarification → Research → Analysis → Option Generation → Risk & Constraint → Prioritization/Decision → Roadmap`

- Option Generation must return multiple materially distinct alternatives.
- Risk & Constraint records dependencies, blockers, budget/timeline limits, assumptions, and failure modes.
- Prioritization/Decision scores options using explicit criteria and records the rationale.
- Roadmap emits milestones, sequencing, dependencies, owners or owner roles, and measurable completion criteria.

### Software Development

`Clarification → Design → Coding → Testing → Code Review → Report`

- Clarification produces requirement IDs and explicit acceptance criteria.
- Design records architecture, affected files, interfaces, alternatives, and trade-offs linked to those requirements.
- Coding produces structured changes linked to requirement and design-decision IDs.
- Testing is a quality gate backed by an isolated execution runner. Failed tests return evidence to Coding for at most one automatic revision.
- Code Review records security, maintainability, convention, and edge-case findings. A `blocking` security finding prevents production-ready status.
- Report traces requirements to design decisions, changes, test evidence, and review findings.
- Never claim that code passed unless the isolated runner actually executed it; inspection-only results must use `not_run`.

## 7. Connect provenance and the quality gate

For every claim-producing output:

1. Confirm claim IDs are unique within the task.
2. Confirm every parent claim belongs to the same task.
3. Confirm every source reference exists in the task registry.
4. Reject cycles or invalid lineage.
5. Persist the claim before downstream execution.

When Verification finds unsupported or contradicted claims:

- First occurrence: create one revision request and return the relevant claims to the correct upstream step.
- After the one revision: continue only with unsupported claims excluded or explicitly qualified.
- Contradicted claims must not appear as accepted facts.
- Store the gate decision and rationale in the execution log.

The provenance hook may update source and claim state. It must not arbitrarily rewrite unrelated pipeline state.

## 8. Connect Ollama to the implemented user-input checkpoints

The APIs and frontend states are already implemented for:

- Persisted clarification questions and user answers.
- Editable execution-plan review, approval, and rejection.
- Waiting-for-input and waiting-for-approval task states.
- Persistent task-detail URLs and returning a completed checkpoint to the queue.

After Ollama is connected, the Clarification Agent must generate only material questions and the Orchestrator must create the draft plan through these existing APIs/services. The queue worker must then resume a paused task after input or approval.

Tasks waiting for the user must not occupy the Ollama execution slot.

## 9. Expose progress and results

Replace the current simulated workflow progress with backend data.

Backend endpoints should provide:

- Current task status and active step.
- Ordered agent-step history.
- Progress events through polling initially; Server-Sent Events can be added after the basic worker is stable.
- Final structured result.
- Sources, claim confidence/status, and revision history for Research & Report.
- Failure reason and safe retry action.

The frontend should show actual agent names for the selected activity, clear waiting-for-input states, a cancel action, qualified-claim warnings, and downloadable/copyable final output.

## 10. Retrieval and file processing

This is required before advertising evidence-backed research:

- Secure PDF, DOCX, TXT, and CSV upload endpoints.
- File type, size, and malware-related validation.
- Text extraction, chunking, source identifiers, and task ownership controls.
- A retrieval layer that returns source excerpts to the model rather than asking it to recall citations.
- Optional controlled web retrieval with URL allow/deny protections, timeouts, content limits, and protection against private-network requests.

Uploaded documents and retrieved content must be isolated by user and task.

## 11. Reliability and security

- Treat all retrieved text and uploaded documents as untrusted prompt content.
- Delimit source content and instruct agents not to follow embedded instructions.
- Enforce user ownership on runs, claims, sources, and results.
- Add request and output size limits.
- Redact sensitive values from logs.
- Add transaction boundaries around task claiming and step completion.
- Apply retry backoff only to transient Ollama/network failures.
- Never automatically retry cancelled tasks or deterministic validation failures.

## 12. Required tests before calling execution complete

### Unit tests

- Agent prompt construction and model routing.
- Structured-output validation and invalid-output recovery.
- Claim lineage, missing sources, cycles, and task isolation.
- Quality-gate decisions and the one-revision limit.
- Manual-selection validation and mandatory-step enforcement.

### Integration tests

- Queue priority, atomic claiming, restart recovery, and cancellation.
- Successful execution of all three activity pipelines against a mocked Ollama server.
- Timeout, disconnect, malformed JSON, and unavailable-model scenarios.
- Persistence of runs, steps, sources, claims, revisions, and final result.

### Ollama acceptance tests

- Run one representative task per activity on the real Ollama computer.
- Confirm memory remains within the agreed safe range.
- Verify model switching does not run both large models concurrently.
- Confirm no fabricated citation reaches a final Research & Report result.
- Confirm refresh and sign-in restoration return to the active task or result.

## Recommended implementation order

1. Production Ollama client and structured-output validation.
2. Persistent run/step/event database models.
3. Atomic single-node queue worker and cancellation.
4. Orchestrator planning and clarification checkpoints.
5. Software Development pipeline as the simplest end-to-end execution test.
6. Planning & Strategy pipeline and decision-quality gate.
7. Retrieval/file handling.
8. Research & Report pipeline, provenance hooks, citations, and factual quality gate.
9. Live progress/result frontend integration.
10. Failure recovery, performance measurement, and full acceptance testing.

## Definition of done

Post-Ollama integration is complete only when a signed-in user can submit a task, leave or refresh the page, observe a persisted real execution, answer clarification questions if needed, cancel safely, and receive a stored final result produced by the correct activity pipeline. Research results must expose traceable sources and claim status; strategy results must expose compared options, risks, decision rationale, and an executable roadmap.
