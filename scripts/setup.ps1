$ErrorActionPreference = "Stop"
$ScriptsDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$RepoRoot = Resolve-Path (Join-Path $ScriptsDir "..")
Set-Location $RepoRoot

New-Item -ItemType Directory -Force -Path backend/data | Out-Null

Push-Location backend
python -m venv .venv
.\.venv\Scripts\python -m pip install --upgrade pip
.\.venv\Scripts\pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
Pop-Location

Push-Location frontend
npm install
Pop-Location

Write-Host "Done. Activate backend\.venv, run uvicorn from backend/, and npm run dev from frontend/."
