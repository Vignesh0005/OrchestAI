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

Useful endpoints:

- `GET /api/health`
- `GET /api/system/status`
- `GET /api/system/ollama/health`
- `POST /api/system/ollama/test`
- `GET /api/activities`
- API documentation: `http://localhost:8000/docs`

## Tests

```powershell
python -m pytest
```
