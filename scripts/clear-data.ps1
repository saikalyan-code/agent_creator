$ErrorActionPreference = "Stop"
$ScriptsDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$RepoRoot = Resolve-Path (Join-Path $ScriptsDir "..")
$dataDir = Join-Path $RepoRoot "backend\data"

if (-not (Test-Path $dataDir)) {
    Write-Host "Nothing to clear (backend\data missing)."
    exit 0
}

$names = @(
    "app.db", "app.db-wal", "app.db-shm",
    "demo_analytics.db", "demo_analytics.db-wal", "demo_analytics.db-shm"
)
foreach ($name in $names) {
    $p = Join-Path $dataDir $name
    if (Test-Path $p) {
        Remove-Item $p -Force
        Write-Host "Removed $name"
    }
}

Write-Host "Done. Restart the backend for an empty app database."
Write-Host "Docker Compose: run ``docker compose down -v`` once if old runs persist from volume orchestrator-data."
