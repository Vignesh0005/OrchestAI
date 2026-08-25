# OrchestAI Project Context

## Current scope

- OrchestAI is currently a project prototype, not a commercial product.
- Prior commercial concepts are optional future ideas only and must not expand the present implementation scope.
- Do not prioritize licensing, paid tiers, enterprise administration, SSO, compliance packaging, proprietary-code protection, signed auto-updaters, multi-platform commercial installers, or marketplace distribution.
- Keep the implementation understandable, demonstrable, and achievable for the project team.
- The immediate goal is a working web frontend, FastAPI backend, Ollama integration, activity-based multi-agent workflow, automatic model choice, and a simple second-laptop compute-node demonstration.
- The deferred Node Agent installer, secure pairing, native service, and advanced node scheduling design is documented separately in `ADVANCEMENT_STAGE_2.md` and must not block Stage 1.

## Confirmed decisions

- Complete the frontend before integrating the backend.
- Backend integration is intentionally deferred.
- OrchestAI must use locally hosted models through Ollama.
- Future FastAPI services should connect to Ollama rather than assuming a cloud-hosted model API.
- Keep the model integration configurable so model names and Ollama's base URL can be changed without frontend modifications.

## Stage 1 backend progress

- Backend implementation has started in `backend/`.
- FastAPI foundation, CORS configuration, environment configuration, API health, activity catalogue, Ollama health/model detection, and an Ollama generation test endpoint are implemented.
- The frontend now polls `/api/system/status` and displays backend/Ollama connectivity with a graceful offline state.
- PostgreSQL, authentication, clarification, execution planning, workflow persistence, streaming, and real task execution remain pending.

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
2. Software Development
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

- Research and Report: Research, Analysis, Report, Evaluation.
- Software Development: Planning, Coding, Testing (later), Documentation/Report, Evaluation.
- Planning and Strategy: Research, Planning, Risk (later), Evaluation, Report.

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

Frontend requirements for this feature:

- A Compute Nodes navigation area.
- Node cards showing status, available memory, accelerator, installed models, active jobs, and heartbeat freshness.
- A pairing-code flow.
- A resource-aware routing preview explaining why a node was selected.
- UI values remain demonstrative until FastAPI supplies live node telemetry.

## Model selection product rule

Do not present ordinary users with a large model catalogue or multiple equivalent model choices.

- OrchestAI automatically selects the most effective safe model configuration from the paired node's measured RAM, VRAM, CPU/GPU capability, installed models, current free capacity, and the selected activity.
- The default interface presents one **Recommended configuration**, a concise explanation, the selected node, expected memory range, context limit, and estimated execution time.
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
