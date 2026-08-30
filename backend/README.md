# OrchestAI Backend

FastAPI service for OrchestAI's activity-first multi-agent workflows.

## Run locally

```powershell
cd C:\Users\vigne\Desktop\OrchestAI\backend
Copy-Item .env.example .env
python -m uvicorn app.main:app --reload --port 8000
```

Alternatively, from the backend directory run:

```powershell
.\start.ps1
```

## Ollama Cloud-only setup

Sign in and register the Cloud model through the local Ollama proxy:

```powershell
ollama signin
ollama pull gpt-oss:20b-cloud
ollama list
```

Use this backend configuration:

```env
OLLAMA_BASE_URL=http://127.0.0.1:11434
OLLAMA_CLOUD_MODE=true
OLLAMA_TIMEOUT_SECONDS=120
GENERAL_MODEL=gpt-oss:20b-cloud
CODING_MODEL=gpt-oss:20b-cloud
```

The localhost URL is only the authenticated Ollama proxy; inference is executed by the explicitly named `:cloud` model. OrchestAI never falls back to a local model. A Cloud authentication, quota, availability, or model error is surfaced as a workflow failure.

For direct `https://ollama.com` API access instead, set `OLLAMA_BASE_URL=https://ollama.com`, configure `OLLAMA_API_KEY`, and use direct Cloud API model names without the `-cloud` suffix.

## PostgreSQL authentication setup

PostgreSQL 18 is installed on the current development machine. In `.env`, set `DB_PASSWORD` to the password chosen during PostgreSQL installation and replace `SESSION_SECRET` with a long random value. Then run:

```powershell
.\setup_postgres.ps1
```

The setup creates the `orchestai` database when needed and initializes the `users` table. The application stores only bcrypt password hashes and sends authentication through an HttpOnly session cookie.

Useful endpoints:

- `GET /api/health`
- `GET /api/system/status`
- `GET /api/system/ollama/health`
- `POST /api/system/ollama/test`
- `GET /api/activities`
- `POST /api/auth/signup`
- `POST /api/auth/signin`
- `GET /api/auth/me`
- `POST /api/auth/logout`
- API documentation: `http://localhost:8000/docs`

## Tests

```powershell
python -m pytest
```
## Database migrations

Schema changes are versioned with Alembic. `start.ps1` applies pending migrations automatically before FastAPI starts. To apply them manually:

```powershell
python -m alembic upgrade head
```

The current migrations preserve an existing authentication/task database and add task runs, agent steps, execution events, results, provenance, clarification questions, execution plans, and task documents.

## Workflow preparation APIs

- `GET/POST /api/tasks/{task_id}/clarifications`
- `POST /api/tasks/{task_id}/clarifications/{question_id}/answer`
- `GET/PUT /api/tasks/{task_id}/plan`
- `POST /api/tasks/{task_id}/plan/approve`
- `GET/POST /api/tasks/{task_id}/documents`

Document upload accepts task-owned PDF, DOCX, TXT, and CSV files up to 10 MB for Research & Report and Planning & Strategy. Files are extracted in memory; the current Stage 1 database stores extracted text and metadata rather than loose raw files.

Scanned/image-only PDFs use a local OCR fallback. Install the Python requirements and Tesseract 5 on Windows:

```powershell
python -m pip install -r requirements.txt
winget install --id tesseract-ocr.tesseract --exact
```

OCR is invoked only when normal PDF extraction finds almost no selectable text. It processes at most 20 pages, records confidence/truncation metadata, and asks for confirmation when extraction confidence is low.

Approved tasks are automatically executed by a single priority-aware worker (`AUTOMATIC_QUEUE_ENABLED=true`). Failed workflows can be resumed with `POST /api/tasks/{task_id}/retry`; completed steps and evidence are preserved and execution restarts at the failed step.

Live workflow updates are available as authenticated Server-Sent Events from `GET /api/tasks/{task_id}/events/stream`. Running workflows can be cancelled with `POST /api/tasks/{task_id}/run/cancel`; cancellation takes effect safely after the current external/model request returns and before the next agent starts.
## Portable demo login

For a cloned copy that should run without installing PostgreSQL, use:

```powershell
cd backend
python -m pip install -r requirements.txt
.\start_demo.ps1
```

This creates an ignored local SQLite database, applies all migrations, and seeds this development-only account:

- Email: `demo@orchestai.local`
- Password: `OrchestAI-Demo-2026!`

The fixed account is rejected outside `APP_ENV=development`. Normal `start.ps1` does not create it unless `ENABLE_DEMO_ACCOUNT=true` is explicitly configured. Never use the demo launcher for a deployed instance.
# Data-analysis sandbox

The **Data Analysis & Insights** activity executes model-written Python in an isolated Docker container. Install Docker Desktop, start its engine, and build the image once from the `backend` directory:

```powershell
docker build -t orchestai-python-sandbox:latest .\sandbox
```

The runtime disables networking, uses a read-only container filesystem, permits writes only to the output mount and `/tmp`, and caps each execution at one CPU, 512 MB RAM, 128 processes, and 30 seconds. If Docker or the image is unavailable, analysis is reported as not computed; OrchestAI does not ask the language model to guess the missing result.
