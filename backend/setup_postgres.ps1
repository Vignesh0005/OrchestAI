$ErrorActionPreference = "Stop"
$psql = "C:\Program Files\PostgreSQL\18\bin\psql.exe"
$envFile = Join-Path $PSScriptRoot ".env"

if (-not (Test-Path $psql)) {
    throw "PostgreSQL 18 psql was not found at $psql"
}
if (-not (Test-Path $envFile)) {
    throw "backend/.env was not found. Copy .env.example to .env first."
}

function Get-EnvironmentValue([string]$name, [string]$fallback = "") {
    $prefix = "$name="
    $line = Get-Content $envFile | Where-Object { $_.TrimStart().StartsWith($prefix) } | Select-Object -Last 1
    if ($null -eq $line) { return $fallback }
    $value = $line.Substring($line.IndexOf("=") + 1).Trim()
    if (($value.StartsWith('"') -and $value.EndsWith('"')) -or ($value.StartsWith("'") -and $value.EndsWith("'"))) {
        $value = $value.Substring(1, $value.Length - 2)
    }
    return $value
}

$dbHost = Get-EnvironmentValue "DB_HOST" "127.0.0.1"
$dbPort = Get-EnvironmentValue "DB_PORT" "5432"
$dbName = Get-EnvironmentValue "DB_NAME" "orchestai"
$dbUser = Get-EnvironmentValue "DB_USER" "postgres"
$dbPassword = Get-EnvironmentValue "DB_PASSWORD"

if ([string]::IsNullOrWhiteSpace($dbPassword) -or $dbPassword -eq "YOUR_POSTGRES_PASSWORD") {
    throw "Set DB_PASSWORD in backend/.env before running this setup."
}

$previousPassword = $env:PGPASSWORD
try {
    $env:PGPASSWORD = $dbPassword
    Write-Host "Checking PostgreSQL connection..."
    $exists = & $psql --no-password -h $dbHost -p $dbPort -U $dbUser -d postgres -tAc "SELECT 1 FROM pg_database WHERE datname='$dbName'"
    if ($LASTEXITCODE -ne 0) {
        throw "Could not connect to PostgreSQL. Check DB_USER and DB_PASSWORD in backend/.env."
    }
    $existsText = if ($null -eq $exists) { "" } else { ($exists | Out-String).Trim() }

    if ($existsText -ne "1") {
        & $psql --no-password -h $dbHost -p $dbPort -U $dbUser -d postgres -c "CREATE DATABASE $dbName"
        if ($LASTEXITCODE -ne 0) { throw "Connected, but could not create the OrchestAI database." }
        Write-Host "Created PostgreSQL database: $dbName"
    } else {
        Write-Host "PostgreSQL database already exists: $dbName"
    }
} finally {
    if ($null -eq $previousPassword) {
        Remove-Item Env:\PGPASSWORD -ErrorAction SilentlyContinue
    } else {
        $env:PGPASSWORD = $previousPassword
    }
}

python -m app.init_db
if ($LASTEXITCODE -ne 0) { throw "Database exists, but schema initialization failed." }
