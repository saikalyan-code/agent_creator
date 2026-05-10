# Agent Orchestration

Prototype platform to define **agents** with optional tools, wire them in a **linear workflow** (Start → Agent(s) → End) in the UI, and **run** them against **Ollama**. Optional **Telegram** bot enqueues runs by workflow slug.

## Video demos

- [Demo 1](https://www.youtube.com/watch?v=45HnUM-LBlM)
- [Demo 2](https://www.youtube.com/watch?v=2ien7wvmUus)

---

## Why this stack (short)

| Layer | Choice | Rationale (assignment-friendly) |
|--------|--------|--------------------------------|
| **API** | FastAPI | Async-first HTTP API, automatic OpenAPI docs, and straightforward integration with background jobs—easy to justify for a service that orchestrates LLM calls. |
| **Orchestration** | LangGraph | Models workflows as an explicit graph/state machine instead of nested callbacks, which simplifies explaining control flow and tracing in write-ups. |
| **LLM** | Ollama + LangChain | Runs models locally without cloud keys; reproducible on a marker’s machine if Ollama is installed. |
| **Persistence** | SQLite | Single-file DB, no separate database server—appropriate scope for a coursework prototype. |
| **UI** | React + Vite | Familiar component model for forms (agents, graph builder, run view) and fast iteration during development. |

**If this were production:** swap SQLite for **PostgreSQL** (or another managed DB), call **hosted LLM APIs** with secrets management and quotas, add **authentication**, **structured logging/metrics**, run behind an **HTTPS reverse proxy**, and use **Telegram webhooks** (not polling) or a dedicated worker queue (**Redis**, **Celery**, cloud tasks) for outbound messaging at scale.

---

## Setup (Docker only)

**Prerequisites**

- [Docker](https://docs.docker.com/get-docker/) with Compose  
- [Ollama](https://ollama.com/) on the host, with a model pulled, e.g. `ollama pull llama3.2:1b`  
- So the container can reach Ollama on your machine, run Ollama listening on all interfaces when needed, e.g. `OLLAMA_HOST=0.0.0.0 ollama serve` (especially on Linux).

**Steps**

1. Clone the repo and open a terminal at the **repository root** (where `docker-compose.yml` is).

2. Copy `.env.example` to `.env` and set variables as needed:
   - **`TELEGRAM_BOT_TOKEN`** — from [@BotFather](https://t.me/BotFather); leave empty to disable the Telegram thread.

3. Start the stack:

   ```bash
   docker compose up --build
   ```

4. Open **http://localhost:8080** (Compose maps **8080 → 8000**). Flow: **Agents & tools** → **Workflow builder** → **Run**.

**Telegram (optional)** — After the token is set and the stack restarted, in chat with your bot: `/workflow <slug>` (slug appears in the UI next to the workflow name), then send your prompt.

**Reset app data** — `docker compose down -v` removes the named volume and clears stored workflows/runs; bring the stack up again to start empty.

---

LLM URL and model default inside the container: `OLLAMA_BASE_URL=http://host.docker.internal:11434` and `OLLAMA_MODEL=llama3.2:1b` (override via `docker-compose.yml` if required).
