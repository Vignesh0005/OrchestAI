$ErrorActionPreference = "Stop"

$env:APP_ENV = "development"
$env:DATABASE_URL = "sqlite:///./orchestai-demo.db"
$env:ENABLE_DEMO_ACCOUNT = "true"
$env:SESSION_SECRET = "local-demo-session-secret-not-for-deployment"

python -m alembic upgrade head
python -m app.seed_demo
Write-Host "Demo login: demo@orchestai.local / OrchestAI-Demo-2026!"
Write-Host "Starting without auto-reload so active Ollama workflows are not interrupted by file changes."
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
