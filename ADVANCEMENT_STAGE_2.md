# OrchestAI Advancement — Stage 2

## Private Ollama Node Agent and Installer

**Status:** Deferred future advancement  
**Current project dependency:** None  
**Stage 1 approach:** FastAPI connects directly to a firewall-restricted Ollama instance on the second laptop.

## 1. Purpose

Stage 2 replaces direct access to remote Ollama with a lightweight **OrchestAI Node Agent** installed on every computer that provides model inference.

The Node Agent will:

- Detect system hardware and available capacity.
- Detect whether Ollama is installed and healthy.
- Report installed and currently loaded Ollama models.
- Pair the computer with an OrchestAI backend.
- Receive authenticated inference jobs.
- Call Ollama locally through `127.0.0.1:11434`.
- Stream model output and performance metrics back to FastAPI.
- Report heartbeats and node availability.
- Allow OrchestAI to select a suitable node and model automatically.

This avoids exposing the unauthenticated Ollama API directly across the network.

## 2. Proposed architecture

```text
Browser
   |
   v
OrchestAI React frontend
   |
   v
FastAPI backend
   |-- Node registry
   |-- Job queue
   |-- Resource-aware scheduler
   |-- Workflow engine
   |-- Execution history
   |
   +------ authenticated HTTPS/WebSocket ------+
                                                  |
                                         OrchestAI Node Agent
                                                  |
                                                  v
                                      Ollama on 127.0.0.1:11434
```

The browser must never communicate directly with the Node Agent or Ollama. FastAPI remains the trusted control point.

## 3. Distribution options

### Option A — NPM package containing the complete agent

Example:

```powershell
npx @orchestai/node-agent setup
```

Advantages:

- Fastest prototype implementation.
- Familiar installation for developers.
- Easy cross-platform JavaScript development.

Disadvantages:

- Requires Node.js on every compute computer.
- Package source is easily inspectable.
- Long-running background-service setup is more complicated.
- The terminal may need to remain open during early versions.

Use this only for a development prototype.

### Option B — NPM bootstrapper plus native agent

Example:

```powershell
npx @orchestai/node-agent setup
```

The npm package performs only these operations:

1. Detect the operating system and architecture.
2. Download the matching Node Agent binary.
3. Verify its checksum and signature.
4. Start the pairing workflow.
5. Optionally register it as a background service.

Advantages:

- Keeps the convenient `npx` experience.
- Node.js is not needed after installation.
- Native agent can consume less memory.
- Better background-service support.

Disadvantages:

- Requires binary builds and release hosting.
- Adds checksum, versioning, and update responsibilities.

This is the recommended advanced developer installation method.

### Option C — Native installer

Examples:

```text
OrchestAI-Node-Agent-Setup.exe
OrchestAI-Node-Agent.pkg
orchestai-node-agent.deb
```

Advantages:

- Best experience for nontechnical users.
- Can register a background service automatically.
- Does not require Node.js or Python.
- Can provide uninstall and repair flows.

Disadvantages:

- Highest packaging and testing effort.
- Separate operating-system builds are required.
- Code-signing may be needed to prevent security warnings.

This should be considered only after the Node Agent protocol is stable.

### Option D — Docker container

Example:

```powershell
docker run orchestai/node-agent
```

Advantages:

- Reproducible environment.
- Suitable for Linux servers and technical deployments.
- Straightforward version pinning and rollback.

Disadvantages:

- Docker is an additional prerequisite.
- Hardware and GPU discovery may require extra permissions.
- Accessing host Ollama requires networking configuration.

Use as an optional Linux/server deployment method.

## 4. Recommended implementation language

### Recommended: Go

Go is appropriate for the native Node Agent because it provides:

- A single compiled executable.
- Low idle memory use.
- Cross-platform builds.
- Strong HTTP, WebSocket, TLS, and JSON support.
- Straightforward concurrency and cancellation.
- Libraries for Windows services and Linux daemons.

The FastAPI backend remains Python. The agent and backend communicate through versioned JSON messages.

Alternative languages:

- **Python:** fastest to prototype and shares knowledge with FastAPI, but requires packaging a runtime or creating a larger executable.
- **Node.js:** fastest if the team prefers TypeScript, but requires a runtime unless bundled.
- **Rust:** excellent resource usage and safety, but has a steeper implementation curve.

Recommended progression:

```text
Protocol prototype       Python or TypeScript
Stable Node Agent        Go
Optional bootstrapper    Small npm package
Later desktop installer  Signed native installer
```

## 5. Setup and pairing workflow

### Step 1 — Start setup

Developer method:

```powershell
npx @orchestai/node-agent setup
```

Native method:

```text
Open OrchestAI Node Agent Setup
```

### Step 2 — Detect Ollama

The installer must perform both checks:

1. Determine whether the `ollama` executable exists.
2. Request a health/version endpoint from `http://127.0.0.1:11434`.

Possible states:

| State | Setup action |
|---|---|
| Installed and running | Continue |
| Installed but stopped | Ask permission to start Ollama |
| Missing | Offer official Ollama installation |
| Running but outdated | Provide update instructions |
| API unreachable | Display diagnostics and retry |

### Step 3 — Install Ollama when missing

The installer must not silently install third-party software.

Display:

```text
Ollama was not detected.

OrchestAI requires Ollama to run models on this computer.
Installation source: Official Ollama distribution

[Cancel] [Install Ollama]
```

After approval:

- Windows: launch the official `OllamaSetup.exe` installer.
- macOS: link to or open the official Ollama application installer.
- Linux: display reviewed official installation instructions or support a documented administrator-approved command.

After installation, wait for the local Ollama API and verify its version.

### Step 4 — Collect system information

Collect only operational information:

- Operating system and architecture.
- CPU model, cores, and current utilization.
- Total and currently available RAM.
- GPU name and available VRAM when detectable.
- Disk space available for models.
- Ollama version.
- Installed model names and metadata.
- Currently loaded models.

Do not scan personal files or unrelated applications.

### Step 5 — Pair the node

The web application generates an expiring code:

```text
ORCH-7K42-P9XQ
```

The user enters it into the Node Agent. The agent sends:

```json
{
  "pairing_code": "ORCH-7K42-P9XQ",
  "node_name": "Office Laptop",
  "agent_version": "0.1.0",
  "platform": "windows-amd64",
  "public_key": "generated-node-public-key"
}
```

FastAPI returns:

- A unique node ID.
- A renewable node credential.
- Allowed backend address.
- Heartbeat interval.
- Protocol version.

The pairing code should be single-use and expire after approximately ten minutes.

### Step 6 — Recommend and install one model configuration

The user does not choose from a large catalogue. FastAPI evaluates the reported hardware and intended activity, then returns one recommended configuration.

Example:

```json
{
  "model": "ministral-3:8b",
  "reason": "Best safe general model for the available memory",
  "context_length": 8192,
  "parallel_jobs": 1,
  "estimated_memory_gb": {
    "minimum": 7,
    "maximum": 9
  }
}
```

The user approves the model download. The Node Agent calls the local Ollama API or Ollama CLI and reports progress.

### Step 7 — Run a benchmark

Run a short fixed prompt and record:

- Model load duration.
- Time to first token.
- Prompt-processing speed.
- Generation tokens per second.
- Peak observed RAM and VRAM.
- Completion success or failure.

FastAPI uses these observations to confirm or adjust the recommendation.

### Step 8 — Activate the node

The node becomes `available` only when:

- Pairing is valid.
- Ollama is healthy.
- The recommended model is installed.
- The benchmark succeeds.
- Available memory exceeds the configured safety threshold.

## 6. Node states

| State | Meaning |
|---|---|
| `pairing` | Setup has started but identity is not confirmed |
| `preparing` | Installing or validating a model |
| `available` | Healthy and accepting work |
| `busy` | Running the allowed number of jobs |
| `limited` | Healthy but currently lacks safe free capacity |
| `draining` | Finishing current work without accepting new jobs |
| `offline` | Heartbeats have stopped |
| `error` | Repeated Ollama, model, or hardware failure |
| `revoked` | Backend no longer accepts this node credential |

## 7. Heartbeat protocol

The Node Agent sends a heartbeat approximately every ten seconds:

```json
{
  "node_id": "node-office-01",
  "timestamp": "2026-08-24T12:30:00Z",
  "status": "available",
  "memory": {
    "total_gb": 16,
    "available_gb": 11.4
  },
  "gpu": {
    "name": "RTX 3060",
    "vram_total_gb": 6,
    "vram_available_gb": 4.8
  },
  "ollama": {
    "healthy": true,
    "version": "detected-version"
  },
  "installed_models": ["ministral-3:8b"],
  "loaded_models": ["ministral-3:8b"],
  "active_jobs": 0
}
```

Suggested backend behavior:

- One missed heartbeat: keep the previous state.
- Three missed heartbeats: mark the node offline.
- Heartbeat resumes: verify Ollama before restoring availability.

## 8. Job protocol

### Recommended communication method

Use an outbound WebSocket from the Node Agent to FastAPI.

Benefits:

- The node does not need an inbound public port.
- Jobs and streamed tokens use one authenticated channel.
- Works more easily across local-network and VPN configurations.
- FastAPI can immediately cancel or update jobs.

An HTTPS long-polling implementation can be used for the first prototype if WebSockets add unnecessary complexity.

### Job assignment

```json
{
  "type": "job.assign",
  "job_id": "job-1842",
  "workflow_step_id": "step-coding-02",
  "model": "deepseek-coder-v2:16b",
  "messages": [],
  "options": {
    "context_length": 8192,
    "temperature": 0.1,
    "maximum_output_tokens": 2048,
    "keep_alive": "5m"
  },
  "timeout_seconds": 600
}
```

### Job lifecycle

```text
Queued
  -> Reserved
  -> Assigned
  -> Accepted
  -> Running
  -> Completed

Running
  -> Failed
  -> Cancelled
  -> Interrupted
```

The Node Agent must reject:

- Unknown job schemas.
- Models that are not allowed for the node.
- Requests exceeding context or output limits.
- Duplicate or expired job IDs.
- Jobs received after credential revocation.

## 9. Resource-aware scheduling

FastAPI first filters nodes using mandatory requirements:

- Node is online and authenticated.
- Node belongs to the correct workspace.
- Ollama is healthy.
- Required model is installed or approved for installation.
- Required capability is supported.
- Available memory is above the safe requirement.
- Active jobs are below the configured maximum.

Eligible nodes are ranked using:

```text
score =
    available-memory score
  + available-VRAM score
  + model-already-loaded bonus
  + benchmark-performance score
  - active-job penalty
  - model-switch penalty
  - network-latency penalty
  - recent-failure penalty
```

For 16 GB nodes, default to:

- One loaded model.
- One active inference job.
- Sequential model switching.
- Controlled context length.
- Reserved operating-system memory headroom.

## 10. Automatic model selection

The Node Agent reports facts; FastAPI makes the model decision.

Selection inputs:

- Current available RAM and VRAM.
- Quantized model size.
- Estimated KV-cache requirement.
- Context length required by the task.
- Activity type and required capabilities.
- Benchmark results.
- Currently installed or loaded model.
- Expected model-switch cost.

User-facing output:

```text
Recommended configuration

Activity       Software Development
Node           Office Laptop
Model          DeepSeek Coder V2
Context        8K
Execution      Sequential
Expected RAM   10–13 GB

Reason: Best coding model that safely fits this node.
```

Ordinary users should not receive a large model-selection list. Manual overrides may remain in an optional advanced-development screen.

## 11. Security requirements

- Keep Ollama bound to `127.0.0.1` when using the Node Agent.
- Use TLS for all backend communication.
- Use expiring, single-use pairing codes.
- Generate a unique identity for every node.
- Store credentials using operating-system secure storage when available.
- Support credential renewal and backend revocation.
- Validate every incoming message against a strict schema.
- Do not provide arbitrary shell-command execution.
- Allow only predefined Node Agent operations.
- Limit model names, context sizes, output sizes, job durations, and concurrent jobs.
- Record auditable job IDs without unnecessarily storing private prompt content in agent logs.
- Verify Node Agent releases using signatures and checksums.
- Require explicit approval before installing Ollama or downloading large models.

## 12. Failure recovery

If a node disconnects during inference:

1. Mark the current agent step as interrupted.
2. Preserve output already stored by FastAPI.
3. Release the node reservation after a timeout.
4. Select another eligible node when available.
5. Retry the complete agent step from its last safe workflow checkpoint.
6. Do not attempt to continue halfway through a token stream.

Use idempotency keys so the backend cannot accidentally run the same committed step twice.

## 13. Updates and compatibility

The Node Agent should report:

```json
{
  "agent_version": "0.2.0",
  "protocol_version": "1",
  "minimum_backend_version": "0.2.0"
}
```

Stage 2 may initially use manual updates. Automatic updates should be attempted only after release signing and rollback are implemented.

Compatibility policy:

- Reject unsupported protocol versions clearly.
- Allow a short overlap where the backend supports the current and previous agent version.
- Never update an agent while it is running a job.
- Preserve node identity and configuration across updates.

## 14. Suggested FastAPI data model

### `compute_nodes`

```text
id
name
platform
architecture
status
agent_version
protocol_version
credential_hash
paired_at
last_seen_at
revoked_at
```

### `node_capabilities`

```text
node_id
cpu_model
cpu_cores
ram_total_bytes
gpu_name
vram_total_bytes
ollama_version
last_reported_at
```

### `node_models`

```text
node_id
model_name
model_digest
model_size_bytes
quantization
is_loaded
last_verified_at
```

### `node_jobs`

```text
id
node_id
workflow_step_id
model_name
status
assigned_at
started_at
first_token_at
completed_at
error_code
input_tokens
output_tokens
load_duration_ms
generation_duration_ms
```

### `node_benchmarks`

```text
id
node_id
model_name
context_length
peak_ram_bytes
peak_vram_bytes
load_duration_ms
first_token_duration_ms
tokens_per_second
successful
measured_at
```

## 15. Frontend requirements

Stage 2 frontend screens:

1. **Pair Node** — generates a pairing code and explains installation.
2. **Compute Nodes** — shows available, busy, limited, and offline computers.
3. **Node Details** — shows hardware, Ollama health, installed models, benchmark, and heartbeat.
4. **Recommended Configuration** — displays one automatic model decision and its reason.
5. **Preparation Progress** — shows Ollama setup, model download, verification, and benchmark progress.
6. **Execution Resource Card** — shows the selected node, expected memory, context, and execution mode.
7. **Node Diagnostics** — provides understandable remedies for Ollama/API/connection failures.

Values must be marked as simulated until the frontend is connected to live FastAPI telemetry.

## 16. Implementation phases

### Phase 2.1 — Protocol prototype

- Define versioned JSON schemas.
- Build a minimal agent in Python or TypeScript.
- Report health, memory, and installed models.
- Pair using a temporary code.
- Run one streamed Ollama chat request.

Exit criterion: one remote node completes a FastAPI-assigned inference job without exposing Ollama directly.

### Phase 2.2 — Scheduling

- Add persistent node records.
- Add heartbeats and node states.
- Add job reservations and queueing.
- Enforce one active job on constrained nodes.
- Add retry and cancellation.

Exit criterion: FastAPI safely schedules and recovers jobs across at least two nodes.

### Phase 2.3 — Hardware Fit

- Add hardware telemetry.
- Create model-requirement metadata.
- Add automatic model selection.
- Add the benchmark process.
- Display one recommended configuration.

Exit criterion: model and context recommendations respond correctly to different RAM/VRAM profiles.

### Phase 2.4 — Native agent

- Reimplement or stabilize the agent in Go.
- Add secure credential storage.
- Add Windows service and Linux daemon support.
- Produce versioned binaries.
- Add checksum verification.

Exit criterion: the agent survives restart and reconnects without manual terminal operation.

### Phase 2.5 — Installation experience

- Build the small npm bootstrapper.
- Add Ollama prerequisite detection.
- Add user-approved official Ollama installation.
- Add pairing and diagnostic UX.
- Consider a native installer after the workflow stabilizes.

Exit criterion: a new computer can become an available node through one guided setup flow.

## 17. Testing plan

Test configurations:

- Windows computer with Ollama already running.
- Windows computer with Ollama installed but stopped.
- Computer without Ollama.
- CPU-only 16 GB computer.
- GPU computer with limited VRAM.
- Node that disconnects during generation.
- Node that reconnects after restart.
- Incorrect and expired pairing codes.
- Revoked node credential.
- Model missing after a job is assigned.
- Insufficient memory during model load.
- Backend restart while nodes remain connected.

Test categories:

- Unit tests for schemas and model-fit calculations.
- Integration tests using a mocked Ollama API.
- LAN tests using a real second laptop.
- Failure-injection tests for disconnects and timeouts.
- Security tests for unauthorized jobs and replayed pairing codes.
- Performance tests for streaming and heartbeat load.

## 18. Stage 2 completion criteria

Stage 2 is complete when:

- A user can pair a remote computer through a guided flow.
- Missing Ollama is detected and the user receives an approved installation path.
- The backend receives reliable hardware and model telemetry.
- Ollama is not directly exposed to the browser or wider network.
- OrchestAI automatically selects one safe and effective model configuration.
- Jobs stream through the Node Agent and can be cancelled.
- Offline nodes are detected and failed steps can be retried safely.
- The agent runs in the background and reconnects after restart.
- The current Stage 1 direct-Ollama connection can be migrated without changing the React workflow interface.

## 19. Out of scope for Stage 2

- Subscription billing.
- Enterprise SSO.
- Commercial licensing enforcement.
- Public model marketplace.
- Running arbitrary operating-system commands.
- Unattended installation without user approval.
- Internet-wide exposure of Ollama.
- Supporting every operating system in the first Node Agent release.

The initial target should remain Windows because the current project uses Windows laptops.
