# Supervisor Service — Full Agent Execution Pipeline

## Context

The supervisor-service (port 8002) currently has task CRUD, agent heartbeats, process monitor,
and WebSocket/Redis pub-sub infrastructure — but no actual execution logic. Tasks exist as DB
records with no intelligence behind them.

The goal is to wire a complete execution pipeline:

```
User creates task
  → Supervisor summarizes context (LLM + memory palace)
  → Routes to agent skill (vault / terraform / gitlab / jenkins)
  → Spawns sub-agent (asyncio, non-blocking)
  → Real-time log + status push via WebSocket → Frontend
  → Agent responds with result
  → Supervisor updates memory palace for future reuse
```

---

## Phase 1 Status: ALREADY COMPLETE ✅

- `services/supervisor-service/requirements.txt` — `anthropic>=0.25.0` + `boto3>=1.34.0` already present
- `services/supervisor-service/app/config.py` — LLM + memory palace config block already present
- **Begin implementation at Phase 2.**

---

## Current State (what already exists)

| File | Purpose |
|------|---------|
| `app/routers/tasks.py` | CRUD, clone, logs, step updates, SSE streaming |
| `app/routers/websocket.py` | WS `/ws/tasks/{task_id}` + `/ws/agents` via Redis pub-sub |
| `app/routers/agents.py` | List / get / heartbeat |
| `app/routers/process_monitor.py` | Stats + active task snapshot |
| `app/models/supervisor.py` | Task, TaskStep, TaskLog, TaskResource, Agent |
| `app/schemas/supervisor.py` | All Pydantic I/O schemas |
| `app/config.py` | DB, Redis, auth, CORS, LLM, memory palace config |
| `app/deps.py` | `require_auth`, `require_permission`, `ws_auth` |
| `app/services/jwks_cache.py` | JWT public key caching |
| Redis channel | `tasks:events:{task_id}` — published on status change |
| `Task.metadata` | JSONB — will store context summary |
| `Task.labels` | JSONB — stores `{category, action}` from CreateTaskPage |

**Not yet implemented:** LLM service, memory palace, Supervisor orchestrator (with `spawn_agent`),
skills, execute endpoint, frontend real WS + Execute button, frontend real agent list.

---

## Implementation Plan

### Phase 2 — LLM Service

**NEW `app/services/llm_service.py`**

Single async function:
```python
async def summarize_context(
    task_name: str,
    description: str,
    memory_ctx: str,
    skill: str,
) -> str
```
- `anthropic` provider → `anthropic.AsyncAnthropic` with `claude-sonnet-4-6`
- `bedrock` provider → `boto3` `bedrock-runtime` `invoke_model`
- Prompt: summarize task goal + relevant memory context + skill → return concise execution plan string

---

### Phase 3 — Memory Palace Service

**NEW `app/services/memory_service.py`**

Manages `./memory/` directory with per-skill markdown files:
```
services/supervisor-service/memory/
  global.md       ← cross-skill learnings
  vault.md
  terraform.md
  gitlab.md
  jenkins.md
```

Methods:
```python
async def read_context(skill: str) -> str
    # reads memory/{skill}.md + memory/global.md, returns combined string

async def append_result(skill: str, task_code: str, summary: str) -> None
    # appends timestamped entry to memory/{skill}.md
```

Entry format:
```markdown
## TASK-20260421-XXXX — 2026-04-21T11:30:00Z
<result summary written by LLM after task completes>
```

---

### Phase 4 — Supervisor Orchestrator (with `spawn_agent` as a function)

**NEW `app/services/supervisor.py`**

The Supervisor *is* the runner. No separate `agent_runner` module. All orchestration lives
in one file, with `spawn_agent` as an internal function — matching the pipeline model:

```
run_task (orchestrator)
  ├── summarize_context   (LLM + memory palace)
  ├── resolve_skill       (routes by task.labels.category)
  ├── spawn_agent         ← the function the Supervisor calls to launch + monitor sub-agent
  └── update_memory       (writes result back to memory palace)
```

**Top-level function** (fired via `asyncio.create_task` from the execute router):

```python
async def run_task(task_id: UUID) -> None:
    """Orchestrate the full execution pipeline for a single task."""
    # 1. Open DB session, load task with steps
    # 2. Mark task running, publish status_changed event
    # 3. context_summary = await summarize_context(task)
    # 4. skill = resolve_skill(task.labels["category"])
    # 5. result = await spawn_agent(task, skill, context_summary)
    # 6. await update_memory(skill_name, task.task_code, result)
    # 7. Mark task completed (or failed on exception), publish final event
```

**Spawn function** (owned by Supervisor, not delegated):

```python
async def spawn_agent(task: Task, skill, context_summary: str) -> str:
    """
    Spawn a sub-agent coroutine to execute a skill, monitor its log stream,
    and return the final result summary.
    """
    # Log: "Spawning agent for skill=<name>"
    # Pass a publish_log callback bound to this task_id
    # result = await skill.execute(task, context_summary, publish_log)
    # Log: "Agent finished, result: <summary>"
    # return result
```

**Helpers in the same module:**

```python
async def summarize_context(task: Task) -> str
async def update_memory(skill_name: str, task_code: str, result: str) -> None
def resolve_skill(category: str)                                          # returns the skill module
async def publish_log(task_id, level, message, step_id=None)              # DB insert + Redis publish
```

All plain module-level functions in `app/services/supervisor.py` — no classes, no separate runner.

---

### Phase 5 — Skills (Stub Implementations)

**NEW `app/services/skills/`**
```
app/services/skills/__init__.py
app/services/skills/vault_skill.py
app/services/skills/terraform_skill.py
app/services/skills/gitlab_skill.py
app/services/skills/jenkins_skill.py
```

Each skill exposes a single coroutine:

```python
async def execute(task, context_summary: str, publish_log) -> str
    # step-by-step work + calls publish_log(level, message) for live streaming
    # returns a concise result summary that Supervisor writes into memory palace
```

Skills never touch Redis or the DB directly — `publish_log` callback is handed in by Supervisor.
Initial implementation: structured stubs simulating multi-step work.

---

### Phase 6 — Execute Router

**NEW `app/routers/execute.py`**

```
POST /tasks/{task_id}/execute
```
- Auth: `require_permission("task_queue", "execute")`
- Guard: task must be `queued` or `failed` state
- Reset steps to `pending`, clear `error_message`, set `metadata = {}`
- Fire `asyncio.create_task(supervisor.run_task(task_id))`
- Return `202 Accepted` with current task snapshot

**`app/main.py`** — register:
```python
app.include_router(execute.router)
```

---

### Phase 7 — Frontend: TaskDetailPage

**`services/frontend/src/pages/TaskDetailPage.tsx`** (currently uses mock data)

1. Load real task via `taskService.get(id)`
2. Load initial logs via `taskService.logs(id)`
3. Open WebSocket to `ws://…/ws/tasks/{task_id}?token=<jwt>` on mount; close on unmount
4. Handle incoming WS event types:
   - `log` → append to log list
   - `status_changed` → update status badge + progress bar
   - `step_update` → update step status in timeline
5. Add **Execute** button (visible when `status === 'queued' || status === 'failed'`) that calls
   `taskService.execute(id)` + toast notification

---

### Phase 8 — Frontend: taskService

**`services/frontend/src/services/taskService.ts`** — add:
```ts
execute: (id: string) =>
  api.post<Task>(`/tasks/${id}/execute`).then((r) => r.data),
```

---

### Phase 9 — Frontend: CreateTaskPage Agent Wiring

**`services/frontend/src/pages/CreateTaskPage.tsx`**

Replace hardcoded `agentId = 'Agent-01'` with:
- `useEffect` loading `taskService.agents()` on mount
- `<select>` dropdown populated with real agents (name + status indicator)

---

## WebSocket Event Schema

```jsonc
// Status update
{ "type": "status_changed", "task_id": "...", "status": "running" }

// Log line
{ "type": "log", "level": "INFO", "message": "Context ready", "logged_at": "2026-04-21T…", "step_id": null }

// Step progress
{ "type": "step_update", "step_order": 2, "status": "completed", "duration_ms": 1420 }
```

---

## Critical Files

| File | Action |
|------|--------|
| `services/supervisor-service/app/services/llm_service.py` | NEW |
| `services/supervisor-service/app/services/memory_service.py` | NEW |
| `services/supervisor-service/app/services/supervisor.py` | NEW — orchestrator + `spawn_agent()` + helpers |
| `services/supervisor-service/app/services/skills/` | NEW (5 files) |
| `services/supervisor-service/app/routers/execute.py` | NEW |
| `services/supervisor-service/app/main.py` | Register execute router |
| `services/supervisor-service/memory/*.md` | NEW memory palace files |
| `services/frontend/src/services/taskService.ts` | Add `execute()` |
| `services/frontend/src/pages/TaskDetailPage.tsx` | Real WS + execute button |
| `services/frontend/src/pages/CreateTaskPage.tsx` | Real agent dropdown |

---

## Verification

1. Create task with label `{category: "vault", action: "Create"}` via UI
2. Click **Execute** on task detail — status changes to `running` immediately
3. Log lines stream live in UI via WebSocket as Supervisor progresses (context → spawn_agent → memory update)
4. Task reaches `completed`; `memory/vault.md` has a new timestamped entry
5. Create a second similar Vault task — LLM summarization references prior memory entry
6. Force failure (set status to `failed` via DB) — Execute button re-appears, retry works
