#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

mkdir -p backend/data
cd backend
python3 -m venv .venv
./.venv/bin/pip install --upgrade pip
./.venv/bin/pip install -r requirements.txt
test -f .env || cp .env.example .env
cd "$ROOT/frontend"
npm install
echo "Done. Source backend/.venv, run uvicorn from backend/, npm run dev from frontend/."
