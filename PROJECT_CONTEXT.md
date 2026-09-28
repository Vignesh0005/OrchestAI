# OrchestAI Project Context

## Current authoritative snapshot — 2026-09-28

This section supersedes conflicting historical decisions and checklists below. The older sections remain as implementation history, not current requirements.

- Scope: a project prototype with a React/Vinext frontend, FastAPI backend, PostgreSQL, SQLAlchemy, and Alembic migrations.
- Model execution uses configurable **Ollama Cloud** models through the configured Ollama gateway. The earlier local-only model requirement is superseded; no local-model fallback is requested. The browser talks only to FastAPI.
- Current activities: Research & Report, Planning & Strategy, Software Design & Code Advisory, Data Analysis & Insights, Code Migration Assistant, and Custom Workflow.
- Authentication, session restoration, user ownership, live dashboard counts, priority queue execution, authenticated SSE progress, cancellation, and retry from persisted checkpoints are implemented.
- Research/planning support document extraction, scanned-PDF and image OCR, Exa retrieval, source provenance, qualified unsupported claims, visual requests, and PDF/Word exports. Chart generation depends on usable supported data.
- Data Analysis runs Python in a Docker sandbox and produces computed results/charts. Compiler validation uses a separate Docker image; unsupported toolchains remain explicitly unavailable.
- Software advisory generates up to eight source files and eight test files, validates syntax, persists task/run-owned artifacts and hashes, and supports ZIP downloads. Uploaded software inputs remain limited to three files.
- Software testing uses a temporary Python subprocess workspace with static safety checks, reduced environment, timeouts, and captured per-test evidence. This is not an OS security boundary. Non-Python tests remain proposed when no executable runner is available.
- Implementation Compliance follows Coding, combining semantic requirement review and deterministic placeholder checks. Repairs share at most two rounds with test repairs; accepted changes are revalidated and the full suite reruns.
- Additional checks flag broad model-exception constant fallbacks, detached AWS Stubber instances, and environment tampering. Requirement rows expose executed/skipped-only/none verification. Coverage matching currently uses lexical matching; it does not establish measured code coverage. Static checks have limited alias/data-flow resolution.
- Cross-file and dependency findings share a persisted registry, with final artifact rechecks and deterministic report assembly. Reports preserve failures, unresolved findings, artifact statuses, and limitations.
- Workflow Builder stores user-owned versioned definitions. Published sequential workflows compile to execution plans, pin a snapshot, execute through the queue, and support approval/rejection checkpoints with prior output review and user guidance. Without a Report node, results are explicitly aggregated. Branching and parallel nodes remain out of scope.
- The Ollama System navigation item was removed at the user's request. Multi-node installers and commercial scheduling remain deferred.
- Latest recorded backend validation: 122 passing tests after the compliance additions. This count does not imply a live cloud anomaly-detection run was verified.

### Remaining validation and follow-up work

- Run the anomaly-detection scenario end to end against the configured cloud service and inspect final artifacts, actual test evidence, and exported report.
- Strengthen test-to-requirement mapping beyond lexical matching and broaden static alias/data-flow analysis.
- Extend browser end-to-end coverage for custom workflows, checkpoint resume/reject, uploads, retry, and downloads.
- Keep production deployment hardening and stronger execution isolation separate from prototype functionality.

See `README.md` for setup, `PROJECT_OVERVIEW.md` for the feature overview, and `SOFTWARE_ADVISORY_EXECUTION.md` for execution details.

## Historical context (superseded where noted above)

## Current scope

- OrchestAI is currently a project prototype, not a commercial product.
- Prior commercial concepts are optional future ideas only and must not expand the present implementation scope.
- Do not prioritize licensing, paid tiers, enterprise administration, SSO, compliance packaging, proprietary-code protection, signed auto-updaters, multi-platform commercial installers, or marketplace distribution.
- Keep the implementation understandable, demonstrable, and achievable for the project team.
- The immediate goal is a working web frontend, FastAPI backend, Ollama integration, activity-based multi-agent workflow, automatic model choice, and a simple second-laptop compute-node demonstration.
- The deferred Node Agent installer, secure pairing, native service, and advanced node scheduling design is documented separately in `ADVANCEMENT_STAGE_2.md` and must not block Stage 1.
- The Stage 1 frontend must show only the single Ollama computer configured through FastAPI. Do not display sample computers or provide add/pair-node controls. The navigation label is **Ollama System**, and its values come from the live backend health response.
- Do not display a recommended model in the Ollama System frontend. Show only connection details and models actually reported as installed; model-selection logic may remain internal for later workflow execution.

## Confirmed decisions

- The initial frontend is complete and will continue to evolve alongside backend integration.
- Backend integration is active. PostgreSQL authentication and the persistent task queue are already connected.
- Complete the application/database workflow before connecting real Ollama model execution; Ollama remains the final Stage 1 integration step.
- OrchestAI must use locally hosted models through Ollama.
- FastAPI connects to Ollama rather than assuming a cloud-hosted model API.
- Keep the model integration configurable so model names and Ollama's base URL can be changed without frontend modifications.

## Completed

### Frontend

- Responsive landing page, OrchestAI logo, dark/light themes, sign-up, sign-in, and sign-out interfaces.
- Session restoration after browser refresh; an authenticated user returns to the signed-in section recorded in the `#app/...` URL while the HttpOnly session remains valid.
- Signed-in navigation for Dashboard, New Task, Task History, Agents & Activities, and Ollama System.
- Activity-first Agents & Activities catalogue with expandable workflows and inspectable agent details.
- Three aligned initial activities: Research & Report, Software Design & Code Advisory, and Planning & Strategy.
- Activity-specific specialist definitions, including Verification, Synthesis, Citation/Sourcing, Option Generation, Risk/Constraint, Prioritization/Decision, and Roadmap alongside the shared and software-development agents.
- FastAPI is the single source of truth for the agent catalogue and activity pipelines through `/api/agents` and `/api/activities`; the frontend fetches these definitions and does not maintain duplicate agent chains.
- New Task activity selection, editable request, low/medium/high priority, automatic/manual agent selection, and responsive activity-specific manual agent choices. The selected activity is persisted with every new task and displayed in Task History.
- Frontend reminders that secure document upload is planned for Research & Report and Planning & Strategy.
- Real task history backed by FastAPI/PostgreSQL, including priority, queue position, selection mode, status, submitted time, filtering, and queued-task cancellation.
- Ollama System view shows only the currently configured computer, connection status, version, response latency, and models actually reported as installed. It does not show recommended models or add-node controls.

### Backend

- FastAPI application foundation, configuration, CORS, health endpoints, activity catalogue, and Ollama health/model detection.
- PostgreSQL integration with SQLAlchemy user and task models.
- Email/password authentication with bcrypt password hashes and signed HttpOnly session cookies.
- Sign-up, sign-in, current-user, logout, duplicate-email handling, and authenticated route protection.
- Persistent user-owned task creation, listing, detail lookup, activity association, and queued-task cancellation.
- Global priority queue for the single Stage 1 Ollama resource: high before medium before low, with FIFO ordering inside each priority.
- Backend validation accepts the complete initial specialist catalogue, including Clarification and Coding.
- Automated backend coverage currently passes 7 tests; the frontend lint and production build pass.

## Pending Stage 1 work (historical checklist; most items below are now implemented)

0. Rebrush the signed-in frontend profile area: improve the sidebar profile presentation, account details, profile controls, sign-out placement, collapsed-sidebar behavior, and mobile responsiveness.
1. Build activity-specific intake forms and the Clarification Agent question flow.
2. Generate an execution plan and proposed agent team, then allow the user to approve or edit it.
3. Add workflow/run and agent-step persistence, including status transitions and safe checkpoints.
4. Implement the queue worker so only one constrained Ollama workload runs at a time while additional tasks remain queued.
5. Implement the Orchestrator and reusable agent execution services.
6. Add streaming progress/events from FastAPI to the frontend and replace the remaining demo workflow/dashboard/result data.
7. Implement evaluation, one automatic revision at most, final report assembly, and durable results.
8. Add secure file upload, ownership, type/size validation, extraction, and cleanup for Research & Report and Planning & Strategy.
9. Connect and validate Ollama model execution, automatic internal model selection, timeouts, cancellation, and failure handling.
10. Demonstrate the configured remote Ollama laptop through the Stage 1 LAN connection.
11. Add integration/end-to-end tests for authentication refresh, activity selection, queue processing, workflow execution, and failure recovery.

Current update: local scanned-PDF OCR fallback, automatic priority-aware execution, retry-from-failed-step, authenticated SSE workflow events, safe running-workflow cancellation, structured fallbacks, and the responsive profile UI rebrush are implemented. Backend coverage is now 72 tests. Remaining work is primarily browser-level end-to-end coverage and production hardening.

## Stage 1 backend progress

- Backend implementation has started in `backend/`.
- FastAPI foundation, CORS configuration, environment configuration, API health, activity catalogue, Ollama health/model detection, and an Ollama generation test endpoint are implemented.
- The frontend now polls `/api/system/status` and displays backend/Ollama connectivity with a graceful offline state.
- PostgreSQL email/password authentication is implemented: SQLAlchemy user model, bcrypt password hashes, signed HttpOnly session cookies, sign-up, sign-in, current-user restoration, logout, duplicate-email handling, and frontend form integration.
- PostgreSQL activation requires the developer to enter the local PostgreSQL password in `backend/.env` and run `backend/setup_postgres.ps1`; credentials must not be shared in chat or committed.
- Activity-specific clarification, execution planning, workflow persistence, streaming, and real task execution remain pending.
- Multiple user-owned tasks and priority queue persistence are implemented. Queue order is global for the single Ollama resource: high priority first, then medium, then low, with FIFO ordering inside each priority. Only queued-task cancellation is enabled until the worker exists.
- Rename the frontend control from **Execution Mode** to **Agent Selection**. Automatic means OrchestAI chooses agents; manual means the user chooses them. It does not control parallelism.
- Ollama workflow work remains intentionally deferred until the application/database workflow is ready.

## Expected future integration

Frontend -> FastAPI backend -> OrchestAI orchestrator and agents -> Ollama models

The browser frontend should not connect directly to Ollama. FastAPI should own model requests, orchestration, validation, streaming, errors, and model configuration.

## Agreed backend workflow

Use an activity-first experience:

1. The user selects an activity type.
2. OrchestAI presents an activity-specific intake form.
3. A Clarification Agent identifies missing information and requests only necessary inputs.
4. The Orchestrator generates an execution plan and selects suitable agents.
5. The user can approve or edit the proposed plan and agent selection.
6. Agents execute their tasks, with parallel execution where appropriate.
7. The Evaluation Agent checks the combined work.
8. The Report Agent or result aggregator produces the final response.

Activity types and agents must remain separate. Activities represent user goals; agents are reusable capabilities that can participate in multiple activities.

## Initial activity scope

Implement these first:

1. Research and Report
2. Software Design & Code Advisory
3. Planning and Strategy

Add Data Analysis and Document/Content Creation after the initial orchestration pipeline is stable. File-based Data Analysis must wait until upload handling and safe data processing are implemented.

## Initial reusable agents

- Orchestrator Agent: understands requests, creates plans, selects agents, and controls execution.
- Clarification Agent: detects missing information and generates targeted questions.
- Research Agent: gathers and organizes relevant knowledge.
- Planning Agent: creates steps, architecture, roadmaps, or strategies.
- Analysis Agent: compares information and draws conclusions.
- Coding Agent: generates and reviews code.
- Report Agent: converts agent outputs into a structured final response.
- Evaluation Agent: checks relevance, completeness, consistency, and quality.

Potential later agents include Testing, Data Analysis, Visualization, Risk, and Documentation agents.

## Activity-to-agent defaults

- Research and Report: Clarification, Research, Analysis, Evaluation, Report.
- Software Design & Code Advisory: Clarification, Design, Coding, Testing, Code Review, Report.
- Planning and Strategy: Clarification, Research, Analysis, Planning, Evaluation, Report. Risk is added later.

These are defaults only. The Orchestrator may adapt the selection based on the intake answers, and the user should be able to review or modify the proposed plan before execution.

## Private Ollama Nodes

Treat remote Ollama computers as a first-class commercial product feature called **Private Ollama Nodes**.

- Each model computer runs Ollama plus a lightweight OrchestAI Node Agent.
- The browser communicates only with FastAPI and must never call an Ollama node directly.
- For the commercial architecture, Ollama remains bound to localhost and the authenticated Node Agent makes an outbound connection to FastAPI to request work.
- Nodes register using an expiring one-time pairing code and receive revocable per-node credentials.
- Heartbeats report CPU, RAM, GPU/VRAM, installed models, loaded models, active jobs, health, and last-seen time.
- Node states include available, busy, limited, draining, offline, and error.
- The scheduler filters by availability, permissions, installed model, model capabilities, and free memory, then ranks eligible nodes using load, model-loaded bonus, model-switch cost, network latency, and recent failures.
- Reserve nodes per job and execute only one model workload at a time on constrained 16 GB nodes.
- Preserve partial results and retry failed agent steps from safe workflow checkpoints when a node disconnects.
- Store model load time, first-token latency, token counts, generation speed, total duration, and memory observations for future scheduling estimates.
- Administrators control model installation, model allowlists, node permissions, context/output limits, and node revocation.
- Initial two-laptop prototype may connect FastAPI directly to a firewall-restricted Ollama LAN address. Replace this with the Node Agent before commercial deployment.

Future Stage 2 frontend requirements for this feature (not part of the current Stage 1 UI):

- A Compute Nodes navigation area that replaces or extends the current single-computer Ollama System view.
- Node cards showing status, available memory, accelerator, installed models, active jobs, and heartbeat freshness.
- A pairing-code flow.
- A resource-aware routing preview explaining why a node was selected.
- UI values remain demonstrative until FastAPI supplies live node telemetry.

## Model selection product rule

Do not present ordinary users with a large model catalogue or multiple equivalent model choices.

- OrchestAI automatically selects the most effective safe model configuration from the paired node's measured RAM, VRAM, CPU/GPU capability, installed models, current free capacity, and the selected activity.
- During Stage 1, model selection remains internal and the frontend does not display a recommended model. A future administrative view may explain one selected configuration without presenting a model catalogue.
- Prefer the smallest model that meets the required quality and capability threshold; do not select the largest model merely because it can start.
- Include operating-system and runtime headroom when checking compatibility. Model download size alone is not a sufficient memory estimate.
- Use an optional node benchmark to replace theoretical estimates with observed load time, first-token latency, generation speed, and peak memory.
- Allow OrchestAI to reduce context, disable parallelism, or choose a smaller model automatically when the memory margin is unsafe.
- Keep a fallback model internally for failures, but do not display it as another ordinary choice.
- Put manual model overrides, experimental models, quantization, and context controls behind an administrator-only Advanced settings area.
- Installed-model lists may remain visible on node detail screens for operational transparency; they are informational, not a model-selection menu.

## Node Agent distribution and Ollama prerequisite

- The developer command may be `npx @orchestai/node-agent setup`, but the npm package should be a minimal signed bootstrapper, not the full OrchestAI backend or orchestration implementation.
- The bootstrapper detects the operating system, downloads the appropriate signed native Node Agent, verifies its checksum/signature, installs or starts it, and begins secure pairing.
- The long-running commercial Node Agent should be a compiled native executable/service; do not require Node.js to remain installed or keep a terminal open.
- Client-side binaries necessarily contain the code needed to operate the agent and cannot be made impossible to inspect. Keep proprietary scheduling, orchestration, licensing, and policy logic on the FastAPI server. The local agent should contain only hardware discovery, Ollama communication, secure transport, job execution, updates, and health reporting.
- During setup, check both whether the `ollama` executable exists and whether `http://127.0.0.1:11434/api/version` responds.
- If Ollama is missing, stop pairing and present a clear consent screen offering the official Ollama installer or official installation instructions. Never silently install third-party system software.
- After an approved Ollama installation, verify the binary, wait for the local API to become healthy, detect hardware, select the one recommended model configuration, request approval for the model download, run a short benchmark, and then complete pairing.
- Verify downloaded Node Agent and installer artifacts using published checksums and signatures. Do not pipe remote installation scripts into a shell from the commercial GUI.
## Provenance-aware execution architecture

Research and strategy no longer share a generic evaluation/report pipeline.

- Research & Report: Clarification → Research → Analysis → Verification → Synthesis → Citation/Sourcing → Report.
- Planning & Strategy: Clarification → Research → Analysis → Option Generation → Risk & Constraint → Prioritization/Decision → Roadmap.
- Citation/Sourcing is a `pipeline_hook`, not a sequential LLM agent. It records structured source and claim events throughout the research pipeline.
- Verification and Prioritization/Decision are `quality_gate` components. All other visible specialists use the `sequential_agent` execution model.
- Every agent returns a structured envelope containing human-readable `content`, `claims`, and `sources`. Agents with no claims return an empty list; the engine must not recover provenance by parsing free text.
- A materially new or transformed claim receives a new UUID. Derived claims preserve lineage through `parent_claim_ids` and may reference multiple parents and sources.
- Claim/source provenance is persisted per task in PostgreSQL. Cross-task evidence reuse is explicitly deferred until freshness, authorization, tenant isolation, and source-versioning rules are designed.
- Contradicted or unsupported claims receive at most one automatic revision. If still unresolved, they must be excluded or explicitly qualified; Report must never present them as verified facts.
- The detailed runtime work that begins after Ollama is installed is recorded in `POST_OLLAMA_SETUP_ACTIVITIES.md`.
- Database evolution now uses Alembic migrations applied by `backend/start.ps1` rather than relying on runtime `create_all` as the normal startup path.
- Persistent execution foundations include task runs, agent-step runs, execution events, final results, clarification questions, execution plans, and task-owned document records.
- Clarification answer and plan review/approval APIs are implemented and enforce task ownership.
- Research & Report and Planning & Strategy accept task-owned PDF, DOCX, TXT, and CSV uploads up to 10 MB; extraction occurs in memory and extracted text plus metadata is persisted for later retrieval integration.
- Deferred document enhancement: add local OCR fallback for scanned/image-only PDFs and optional image uploads. Prefer Tesseract initially to preserve the local-first privacy model; invoke OCR only when normal text extraction returns no usable text, enforce page/image and processing limits, record that OCR was used, and surface low-confidence extraction warnings to the user.
- The sidebar profile has a refined signed-in identity card, and obsolete starter-preview tests have been replaced with OrchestAI rendering/catalogue tests.
- Software Design & Code Advisory preserves audit lineage from requirement IDs through design decisions, proposed code changes, test proposals, review findings, and the final report. Until an isolated execution workspace is implemented, tests remain `not_run` and the activity must not claim to modify or execute a real repository.
- The pre-Ollama task checkpoint UI is complete: Task History rows open persistent `#app/task/{id}` details, waiting-for-input/approval statuses are visible, clarification answers can be submitted, and execution-plan steps can be reviewed, edited, approved, or rejected. Ollama later supplies the questions and draft plan; it does not require a new interaction flow.
- Cloned repositories can use `backend/start_demo.ps1` for a portable SQLite-backed demo login (`demo@orchestai.local` / `OrchestAI-Demo-2026!`). The seed is explicitly development-only and disabled during normal startup unless `ENABLE_DEMO_ACCOUNT=true`; database files remain excluded from Git.
