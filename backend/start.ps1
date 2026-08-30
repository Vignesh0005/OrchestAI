$ErrorActionPreference = "Stop"

if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
    Write-Host "Created .env from .env.example. Update OLLAMA_BASE_URL for the remote laptop."
}

python -m alembic upgrade head
python -m app.seed_demo
Write-Host "Starting without auto-reload so active Ollama workflows are not interrupted by file changes."
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
