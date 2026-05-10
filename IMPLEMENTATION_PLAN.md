# Implementation Plan (pending Agent mode)

Your editor rejected switching from Plan mode to Agent mode, so automated file creation was blocked.

**To proceed:** Switch to **Agent** mode in Cursor and ask again: *"implement the codebase per IMPLEMENTATION_PLAN.md"* — or accept an Agent mode switch when prompted.

Below is the concrete build spec aligned with `AI-Engineer-Challenge-Spec.docx.pdf` and your two workflows.

## Requirements mapping

| Spec item | Implementation |
|-----------|----------------|
| LangGraph runtime | `backend/app/runtime/` graphs + `runner.py` |
| Web UI | `frontend/` Vite + React: Agents CRUD, workflow canvas (React Flow), runs/monitoring |
| Persistence | SQLAlchemy + SQLite (`data/app.db`) for agents, workflows, messages, run events |
| Telegram | `python-telegram-bot` polling in FastAPI lifespan |
| 2+ agents per run | Editor graph: Intake, Architect, Draft, Critique, Finalize |
| 2 workflow templates | Paste→Polish, DB Analyst (Understand→Query→GuardExecute→Explain) |
| Async agents | `async` LangGraph nodes + `asyncio` task per run |
| Message history in UI | `messages` table + REST |
| Live monitoring | WebSocket `/ws/runs/{id}` + `run_events` table |
| Token/cost tracking | Parse `usage_metadata` from LangChain responses; store per step |
| Tests | pytest: agent CRUD API, sql_guard, workflow run (mock LLM optional) |
| Single setup | `scripts/setup.ps1` + `scripts/setup.sh` + `README.md` |

## Repository layout

```
agent_orchestration/
  backend/
    app/
      main.py
      config.py
      database.py
      models.py
      schemas.py
      seed.py
      api/
        agents.py
        workflows.py
        runs.py
        websocket.py
      runtime/
        editor_workflow.py
        db_analyst_workflow.py
        sql_guard.py
        runner.py
      telegram/
        bot.py
    data/
      demo_analytics.db          # seeded readonly analytics DB for workflow 2
    requirements.txt
    tests/
  frontend/
    package.json
    vite.config.ts
    src/...
  scripts/
    setup.ps1
    setup.sh
  README.md
```

## Workflow 1 — Paste → Polish

Nodes: **Intake → Architect → Draft → Critique →** (conditional) **→ Draft** or **Finalize**

- Loop condition: `iteration < 2` and critique indicates revision (keyword or mini JSON from LLM).

## Workflow 2 — DB Analyst (simplified)

Nodes: **Understand → Query → GuardExecute (code) → Explain**

- Retry: max 2 returns from GuardExecute to Query on validation/exec failure.
- `GuardExecute`: SELECT-only, blocklisted keywords, forced LIMIT.

## Environment

- `OPENAI_API_KEY` required for LLM nodes.
- `TELEGRAM_BOT_TOKEN` optional; without it, UI + REST still work.

## Demo scripts (Telegram)

- Workflow 1: paste messy paragraph → polished output.
- Workflow 2: "Top 3 customers by revenue" against seeded `demo_analytics.db`.
