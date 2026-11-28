# OrchestAI

OrchestAI is a web-based multi-agent workspace that turns a request into an approved, traceable workflow. It supports research and reporting, planning and strategy, software design and code advisory, code migration, and sandboxed data analysis.

## Public repository scope

This is a partial source checkout. The core orchestration engine, agent pipeline definitions, queue scheduler, workflow compiler, provenance registry, implementation compliance checks, software contract rules, and merged-findings logic are maintained privately and excluded from this public branch.

The frontend and supporting backend code remain available for review. A fresh clone cannot start the complete FastAPI application or run the full backend test suite without the private runtime modules. The setup commands below apply to a complete, authorized checkout containing those modules. Removing files from this branch does not remove versions already published in Git history or downloaded copies.

## Architecture

- Frontend: React 19 with Vinex
- Backend: FastAPI
- Database: PostgreSQL with SQLAlchemy and Alembic migrations
- Models: Ollama Cloud through the backend only
- Retrieval: Exa for live research sources
- Sandboxes: Docker for data analysis and compiler validation
- OCR: local Tesseract for scanned PDFs and image uploads

The browser never connects directly to Ollama, Exa, PostgreSQL, or Docker.

## Activities

- Research & Report: retrieves, verifies, synthesizes, cites, and exports evidence-backed reports.
- Planning & Strategy: compares options, constraints, risks, decisions, and roadmaps.
- Software Design & Code Advisory: produces syntax-validated source artifacts, isolated executable pytest files for Python, bounded repair rounds, merged consistency findings, review findings, and documentation.
- Code Migration Assistant: advises on migrating one uploaded source file while preserving behavior.
- Data Analysis & Insights: executes generated Python against uploaded CSV/XLSX data in a networkless Docker sandbox and produces real charts.
- Workflow Builder: creates, validates, versions, publishes, and executes user-owned sequential workflows. Each run pins a published version and supports approval checkpoints, partial results, and guidance on resume.

## Prerequisites

- Python 3.12+
- Node.js 22.13+
- PostgreSQL
- Docker Desktop
- Tesseract OCR for scanned PDFs and direct PNG/JPEG/WebP/TIFF/BMP uploads
- An Ollama Cloud API key and configured cloud models
- An Exa API key for live research

Never commit `.env`. Rotate any credential that has been pasted into chat, screenshots, logs, or shared files.

## Backend setup

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Enter your PostgreSQL, Ollama, Exa, and session settings in `backend/.env`, then run:

```powershell
.\start.ps1
```

Create the PostgreSQL database first if it does not exist (`.\setup_postgres.ps1`). Normal startup applies Alembic migrations. Set `SEARCH_PROVIDER=exa` to enable retrieval, and configure the local Ollama gateway with access to your cloud models; cloud inference still requires that gateway to be reachable. Model names are configured in the backend, not selected in the browser.

For a development-only SQLite demonstration, use `backend/start_demo.ps1`. It seeds the login `demo@orchestai.local` with password `OrchestAI-Demo-2026!`. Normal startup does not enable that account by default. Never enable the demo account on a public deployment.

API documentation is available at `http://localhost:8000/docs`.

## Frontend setup

```powershell
cd frontend
npm install
npm run dev
```

Open `http://localhost:3000`.

## Docker sandboxes

Build the data-analysis image:

```powershell
cd backend
docker build -t orchestai-python-sandbox:latest .\sandbox
```

Build the compiler-validation image:

```powershell
docker build -t orchestai-compiler-sandbox:latest .\compiler_sandbox
```

Compiler validation runs without network access and reports `passed`, `failed`, or `unavailable`. The bundled image includes Python, JavaScript/TypeScript, Go, Java, C#, Rust, PHP, Ruby, and Kotlin tools. Swift validation is reported as unavailable unless `swiftc` is added to a custom compiler image. Static cross-file mapping still runs when the compiler image or a language tool is unavailable.

## Upload support

- Research and planning: PDF, DOCX, TXT, CSV, PNG, JPEG, WebP, TIFF, and BMP.
- Data analysis: one CSV or XLSX file.
- Code migration: one supported source file.
- Software advisory: up to three related source files.
- Maximum file size: 10 MB per file.

Images are decoded with Pillow, restricted to 25 million pixels, and OCR'd locally with Tesseract. Low-confidence OCR is surfaced as a clarification checkpoint instead of being silently trusted.

## Tests

```powershell
cd backend
python -m pytest -q

cd ..\frontend
npm run lint
npm test
```

## Important limitations

- Software generation includes an Implementation Compliance gate, requirement evidence, placeholder checks, and a shared maximum of two repair rounds. Deterministic checks include silent model fallbacks, detached AWS test stubs, environment tampering, and missing test coverage. These checks are conservative static analysis; requirement coverage currently uses lexical matching and is not runtime code coverage or a proof of correctness.
- Source and test generation support up to eight files each; the three-file limit above applies to uploaded source inputs. Generated artifacts can be downloaded as a ZIP alongside PDF/Word reports.
- The Python subprocess test runner is a prototype isolation mechanism, not an operating-system security boundary for hostile code.

- Generated software code remains advisory and is not automatically written into a user's repository. It is persisted as task-owned downloadable artifacts.
- Stage 1 executes generated Python tests in a temporary subprocess workspace with credential stripping, network blocking, static dangerous-operation checks, per-file timeouts, and a total timeout. Non-Python test execution remains explicitly proposed unless a safe local runner is added.
- Compiler validation checks the uploaded source unit only; missing packages, project configuration, generated files, or framework build steps may still be required.
- OCR quality depends on scan resolution, orientation, contrast, and Tesseract language data.
- Multi-node Ollama installation and hardware-aware scheduling are deferred to a future stage.

## Repository contents

This repository contains the public application source, tests, migrations, sandbox definitions, configuration examples, and this README. Core runtime modules, review documents, generated reports, presentations, local project notes, databases, and credentials are excluded from Git.
