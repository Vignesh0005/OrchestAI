$ErrorActionPreference = "Stop"

if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
    Write-Host "Created .env from .env.example. Update OLLAMA_BASE_URL for the remote laptop."
}

# Ollama Cloud models are still reached through the local Ollama client API.
# Start that lightweight local gateway when it is installed but not listening.
$ollamaReady = $false
try {
    $null = Invoke-RestMethod -Uri "http://127.0.0.1:11434/api/version" -TimeoutSec 2
    $ollamaReady = $true
} catch {
    $ollamaCommand = Get-Command ollama -ErrorAction SilentlyContinue
    $ollamaExecutable = if ($ollamaCommand) { $ollamaCommand.Source } else { Join-Path $env:LOCALAPPDATA "Programs\Ollama\ollama.exe" }
    if (Test-Path -LiteralPath $ollamaExecutable) {
        Write-Host "Starting the local Ollama gateway used by Ollama Cloud models."
        Start-Process -FilePath $ollamaExecutable -ArgumentList "serve" -WindowStyle Hidden
        for ($attempt = 0; $attempt -lt 20 -and -not $ollamaReady; $attempt++) {
            Start-Sleep -Milliseconds 500
            try {
                $null = Invoke-RestMethod -Uri "http://127.0.0.1:11434/api/version" -TimeoutSec 2
                $ollamaReady = $true
            } catch { }
        }
    }
}
if (-not $ollamaReady) {
    Write-Warning "Ollama is not reachable at 127.0.0.1:11434. Model-backed workflows will fail until Ollama is started."
}

python -m alembic upgrade head
python -m app.seed_demo
Write-Host "Starting without auto-reload so active Ollama workflows are not interrupted by file changes."
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
