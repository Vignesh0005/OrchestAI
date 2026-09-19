# OrchestAI

OrchestAI is a web-based multi-agent workspace that turns a request into an approved, traceable workflow. It supports research and reporting, planning and strategy, software design and code advisory, code migration, and sandboxed data analysis.

## Architecture

- Frontend: React 19 with Vinext, served on `http://localhost:3000`
- Backend: FastAPI, served on `http://localhost:8000`
- Database: PostgreSQL with SQLAlchemy and Alembic migrations
- Models: Ollama Cloud through the backend only
- Retrieval: Exa for live research sources
- Sandboxes: Docker for data analysis and compiler validation
- OCR: local Tesseract for scanned PDFs and image uploads

The browser never connects directly to Ollama, Exa, PostgreSQL, or Docker.

## Activities

- Research & Report: retrieves, verifies, synthesizes, cites, and exports evidence-backed reports.
- Planning & Strategy: compares options, constraints, risks, decisions, and roadmaps.
- Software Design & Code Advisory: produces proposed code, tests, review findings, documentation, static cross-file mapping, and optional compiler validation.
- Code Migration Assistant: advises on migrating one uploaded source file while preserving behavior.
- Data Analysis & Insights: executes generated Python against uploaded CSV/XLSX data in a networkless Docker sandbox and produces real charts.
- Workflow Builder: creates, validates, versions, and publishes reusable sequential agent workflows from the sidebar.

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

- Generated software code remains advisory and is not automatically written into a repository.
- Compiler validation checks the uploaded source unit only; missing packages, project configuration, generated files, or framework build steps may still be required.
- OCR quality depends on scan resolution, orientation, contrast, and Tesseract language data.
- Multi-node Ollama installation and hardware-aware scheduling are deferred to Stage 2; see `ADVANCEMENT_STAGE_2.md`.

## Additional documentation

- `PROJECT_CONTEXT.md` — product decisions and implementation history
- `POST_OLLAMA_SETUP_ACTIVITIES.md` — runtime integration notes
- `ADVANCEMENT_STAGE_2.md` — deferred node-agent and multi-machine design
- `WORKFLOW_BUILDER_REQUIREMENTS.md` — Workflow Builder product requirements and MVP boundaries
- `WORKFLOW_BUILDER_DESIGN.md` — persistence, API, graph-validation, and frontend design
