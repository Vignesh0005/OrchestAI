$ErrorActionPreference = "Stop"

if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
    Write-Host "Created .env from .env.example. Update OLLAMA_BASE_URL for the remote laptop."
}

python -m alembic upgrade head
python -m app.seed_demo
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
