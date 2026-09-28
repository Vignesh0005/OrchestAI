# OrchestAI — Project Overview

## What is OrchestAI?

OrchestAI is a web-based, activity-driven multi-agent AI workspace. Instead of sending every request to one general chatbot, OrchestAI breaks a larger task into focused stages and assigns each stage to a specialist agent. An orchestrator coordinates those stages, preserves their outputs, applies quality checks, and produces one final result.

The project is designed to make AI work more structured, reviewable, and traceable. Users can see what activity is being performed, which specialists are involved, when human approval is required, and how the final result was produced.

OrchestAI is currently a project prototype. It is intended to demonstrate a complete multi-agent application rather than commercial licensing, enterprise administration, or marketplace distribution.

## What does OrchestAI do?

A user selects an activity, enters a request, optionally uploads supporting files, and chooses automatic or manual agent selection. OrchestAI then prepares an execution plan, asks clarification questions when necessary, waits for approval, runs the selected specialist stages, records progress, and produces a durable final result.

A typical flow is:

```text
User request
    ↓
Activity selection and file upload
    ↓
Clarification questions
    ↓
Execution plan and user approval
    ↓
Specialist agent workflow
    ↓
Quality gates, verification, and bounded retry
    ↓
Final result, sources, charts, and document exports
```

The browser communicates only with the FastAPI backend. The backend owns authentication, database access, orchestration, model requests, retrieval, file processing, sandbox execution, progress events, and error handling.

## Main activities

### Research & Report

Creates evidence-backed reports from a user question and optional supporting documents.

The workflow can include:

- Clarification
- Research using live Exa retrieval
- Analysis
- Claim verification
- Synthesis
- Citation and source tracking
- Final report generation

The research pipeline prefers relevant and authoritative sources, records source URLs, tracks claims and their lineage, distinguishes supported from unsupported statements, and avoids presenting fabricated citations as verified evidence.

### Planning & Strategy

Turns a goal or business problem into compared options and an actionable roadmap.

The workflow can include:

- Clarification
- Targeted research
- Analysis
- Option generation
- Risk and constraint assessment
- Prioritization and decision support
- Roadmap and execution planning

This activity is intended to explain alternatives, trade-offs, risks, dependencies, priorities, and milestones instead of returning only a generic recommendation.

### Software Design & Code Advisory

Produces an advisory software implementation package without silently claiming that it modified a real repository.

The workflow can include:

- Requirement clarification
- Technical design
- Complete proposed source code
- Dependency assumptions
- Edge-case enumeration
- Executable generated pytest files for Python
- Code-review findings
- Documentation and usage examples
- Cross-file consistency analysis
- Syntax validation for every shipped file and isolated Stage 1 Python test execution
- Final implementation report

Generated files are persisted as task-owned artifacts with hashes. Python files must pass `ast.parse()` before shipping. Executable generated pytest files run in a temporary, restricted subprocess workspace; failures may trigger at most two code-repair rounds, followed by a complete test-suite rerun. Evidence is labelled EXECUTED, FAILED, or PROPOSED without converting real failures back into unexecuted proposals.

### Code Migration Assistant

Analyzes an uploaded source file and proposes a migration while trying to preserve its behavior. It can identify dependencies, local imports, compatibility concerns, behavior differences, and manual verification steps.

This activity is advisory; it does not automatically replace files in the user's repository.

### Data Analysis & Insights

Processes an uploaded CSV or XLSX dataset inside a network-isolated Docker sandbox.

It supports:

- Data profiling
- Generated analysis code
- Real computed results
- Tabular outputs
- Charts and visualizations
- Insight generation
- Final report assembly

Unlike a text-only response, charts and statistics are produced from sandbox-computed dataset results rather than invented values.

### Workflow Builder

Lets signed-in users design and save reusable sequential workflows from registered OrchestAI specialist agents.

Implemented capabilities include:

- Create, rename, describe, edit, and delete workflows
- Add, remove, and reorder specialist agents
- Add a user-approval checkpoint
- Add optional instructions to individual nodes
- Save workflows as Draft or Published
- Persist definitions and ownership in PostgreSQL
- Increment workflow versions when updated
- Validate the graph deterministically before saving

The Orchestrator is a protected system controller and cannot be added as an ordinary workflow node.

The current Workflow Builder stores and validates definitions. Published custom workflows are not yet compiled into execution plans or run through the task queue. Custom execution, branching, parallel nodes, retry nodes, and approval pause/resume behavior are future stages.

## Major features

### Authentication and user isolation

- PostgreSQL-backed user accounts
- Secure password hashing
- Signed HttpOnly session cookies
- Sign-up, sign-in, session restoration, and sign-out
- Ownership checks for tasks, documents, results, and workflows

### Persistent task queue

- Multiple tasks can be submitted
- High, medium, and low priorities
- FIFO ordering within each priority
- Automatic queue execution
- Live task status
- Queued-task cancellation
- Running-workflow cancellation
- Retry from the failed step when a safe checkpoint exists

### Clarification and plan approval

- Agents can request missing information
- Users can answer clarification questions in the task checkpoint UI
- Execution plans show proposed stages and agents
- Users can approve, reject, or edit the proposed plan before execution

### Multi-agent execution

- Activity-specific agent pipelines
- Automatic or manual specialist selection
- Persisted task runs and agent-step runs
- Execution events and final results
- At most one automatic revision for applicable quality failures
- Qualified partial results instead of false success claims

### Live workflow progress

- Authenticated server-sent events
- Actual running-stage status
- Completed-stage indicators
- Failure and retry state
- Final result shown separately from internal specialist details

### Evidence and provenance

- Structured claims and sources
- Source URLs rather than internal identifiers in user-facing reports
- Claim-to-source relationships
- Parent claim IDs for derived information
- Verification status and confidence retained in the verification appendix
- Unsupported claims are excluded or clearly qualified
- Duplicate claims are removed from report appendices

### Search and current information

- Exa search integration
- Domain-specific query generation
- Multiple research angles for planning tasks
- Relevance checks before attaching a source to a claim
- Preference for official, primary, market-research, and reputable business sources over generic aggregators

### File uploads and OCR

Research and planning support:

- PDF
- DOCX
- TXT
- CSV
- PNG
- JPEG
- WebP
- TIFF
- BMP

Normal PDF text extraction is attempted first. Image-only PDFs and direct image uploads can use local Tesseract OCR. Image dimensions and file sizes are limited, and low-confidence OCR is surfaced for user review rather than silently trusted.

Software advisory supports up to three related source files. Data Analysis accepts one CSV or XLSX dataset. Uploads are authenticated, task-owned, type-checked, size-limited, and processed through the backend.

### Charts and structured reports

- Detects explicit chart and visualization requests
- Generates charts when sufficient verified or computed data exists
- Explains visibly when a requested chart cannot be produced
- Supports tables, comparison charts, timelines, and analysis visuals where applicable
- Keeps unverified numbers out of generated charts

### Result exports

Final results can be viewed in the web application and exported as:

- PDF
- DOCX

Exports support structured headings, improved page breaks, code blocks, tables, charts, captions, a table of contents, and a source/verification appendix.

### Docker sandboxes

OrchestAI uses isolated Docker execution for selected activities:

- Data-analysis Python execution
- Compiler-level source validation

Compiler validation can report `passed`, `failed`, or `unavailable`. The configured compiler sandbox supports Python, JavaScript/TypeScript, Go, Java, C#, Rust, PHP, Ruby, and Kotlin. Swift requires a custom image containing `swiftc`.

Sandbox validation does not mean a complete external project was built. Missing packages, framework configuration, generated files, services, or other repository context may still require manual testing.

### Theme and responsive UI

- Landing page
- Light and dark themes
- Responsive authenticated workspace
- Dashboard with live task statistics
- New Task, Task History, Agents & Activities, Workflow Builder, and Profile areas
- Persistent application route after browser refresh
- OrchestAI loading experience and status feedback

## Core architecture

```text
React/Vinext frontend
        ↓
FastAPI backend
        ├── PostgreSQL persistence
        ├── Multi-agent orchestration
        ├── Ollama model access
        ├── Exa web retrieval
        ├── Tesseract OCR
        └── Docker execution sandboxes
```

Main technologies:

- **Frontend:** React 19 with Vinext
- **Backend:** FastAPI and Python
- **Database:** PostgreSQL, SQLAlchemy, and Alembic
- **Model runtime:** Ollama integration through FastAPI
- **Search:** Exa
- **OCR:** Tesseract and Pillow
- **Sandboxing:** Docker
- **Exports:** PDF and DOCX generation libraries

## Design principles

### Activity-first experience

Users select the outcome they want—such as research, planning, or software advice—rather than manually constructing an agent team for every ordinary request.

### Agents are reusable capabilities

Research, Analysis, Verification, Coding, Testing, Report, and other agents can participate in different activities. An activity defines the user goal; an agent defines a specialist responsibility.

### Human review at meaningful checkpoints

Clarification and execution-plan approval allow the user to correct direction before expensive or lengthy execution begins. Workflow Builder approval nodes extend this idea for future custom workflow execution.

### Honest output

OrchestAI distinguishes between:

- Executed and proposed tests
- Verified and unsupported claims
- Computed and model-generated numbers
- Real retrieved sources and unverified narrative
- Advisory code and repository modifications

### Backend-controlled integrations

The frontend never communicates directly with Ollama, Exa, PostgreSQL, OCR tools, or Docker. This keeps credentials, validation, access control, orchestration, and failure handling on the server.

## Current limitations

- Workflow Builder definitions cannot yet be executed.
- Software advisory does not automatically edit a real repository.
- Isolated generated tests are not equivalent to a complete test run inside the user's real repository, dependencies, services, and production environment.
- Compiler validation is limited to available uploaded source context and installed toolchains.
- OCR accuracy depends on document quality and installed language data.
- Search quality depends on the query, source availability, and Exa results.
- Multi-machine Ollama Node Agent pairing and advanced scheduling remain Stage 2 work.
- Production deployment hardening, broader browser-level end-to-end tests, and enterprise capabilities are outside the current prototype scope.

## Project goal

The immediate goal of OrchestAI is to demonstrate that complex AI tasks can be handled more reliably when they are divided into explicit specialist stages, reviewed at checkpoints, supported by real tools and sources, and recorded as a traceable workflow instead of being treated as one opaque chatbot response.
