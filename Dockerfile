# syntax=docker/dockerfile:1

# --- Frontend (Vite + React) ---
FROM node:20-alpine AS ui
WORKDIR /ui

COPY frontend/package.json ./
COPY frontend/package-lock.json* ./
RUN npm install

COPY frontend/ ./
RUN npm run build


# --- Backend (FastAPI + LangGraph) ---
FROM python:3.11-slim

WORKDIR /app

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    # Reach Ollama on the host from inside the container (Docker Desktop / Compose extra_hosts)
    OLLAMA_BASE_URL=http://host.docker.internal:11434 \
    OLLAMA_MODEL=llama3.2:1b \
    # Telegram bot thread calls the API inside the same container
    BACKEND_PUBLIC_URL=http://127.0.0.1:8000 \
    DATABASE_URL=sqlite+aiosqlite:///./data/app.db

COPY backend/requirements-prod.txt ./requirements.txt
RUN pip install --no-cache-dir --upgrade pip && pip install --no-cache-dir -r requirements.txt

COPY backend/app ./app

COPY --from=ui /ui/dist ./static

RUN mkdir -p data

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
