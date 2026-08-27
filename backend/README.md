# OrchestAI Backend

Stage 1 FastAPI service for the OrchestAI frontend and remote Ollama laptop.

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

Update `OLLAMA_BASE_URL` in `.env` to the second laptop's LAN address before testing Ollama. The remote computer must allow the FastAPI computer to reach Ollama on port `11434`; do not expose that port to the public internet.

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
