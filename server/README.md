# EgoSandbox Server

## Run

### 1. Start PostgreSQL and Redis

```bash
docker compose up -d
```

### 2. Create venv and install backend deps

**macOS/Linux:**

```bash
python3 -m venv .venv
source .venv/bin/activate
unset ALL_PROXY all_proxy HTTP_PROXY HTTPS_PROXY http_proxy https_proxy
python -m pip install --upgrade pip setuptools wheel
python -m pip install --no-build-isolation .
```

**Windows (CMD / PowerShell):**

```cmd
python -m venv .venv
.venv\Scripts\activate
set ALL_PROXY=
set all_proxy=
set HTTP_PROXY=
set HTTPS_PROXY=
set http_proxy=
set https_proxy=
python -m pip install --upgrade pip setuptools wheel
python -m pip install --no-build-isolation .
```

> **Note:** The existing `.venv` was originally created on macOS. If you see shebang errors like `bad interpreter`, delete `.venv` and recreate it with the Windows commands above.

### 3. Configure env

```bash
cp .env.example .env
```

On Windows (CMD):

```cmd
copy .env.example .env
```

Set `EGOSANDBOX_XAI_API_KEY` to enable Grok replies.
Default local ports in this scaffold are now:

- PostgreSQL: `5433`
- Redis: `6380`

For frontend CORS in local dev, you can optionally set:

```bash
EGOSANDBOX_WEB_ORIGINS=http://localhost:5173,http://127.0.0.1:5173,http://localhost:5174,http://127.0.0.1:5174
```

### 4. Run migrations

**macOS/Linux:**

```bash
alembic upgrade head
```

**Windows:**

```cmd
.venv\Scripts\alembic.exe upgrade head
```

Or, if the venv is activated:

```cmd
alembic upgrade head
```

### 5. Start API

**macOS/Linux:**

```bash
uvicorn app.main:app --reload
```

**Windows:**

```cmd
.venv\Scripts\uvicorn.exe app.main:app --reload
```

Or, if the venv is activated:

```cmd
uvicorn app.main:app --reload
```

### 6. Start worker

**macOS/Linux:**

```bash
arq app.worker.WorkerSettings
```

**Windows:**

```cmd
.venv\Scripts\arq.exe app.worker.WorkerSettings
```

Or, if the venv is activated:

```cmd
arq app.worker.WorkerSettings
```

## Virtual Environment Layout

- Recommended: use `egoSandbox/server/.venv` for the backend only
- Avoid relying on a shared workspace-level `/Users/otis/Desktop/projects/.venv`
- If your IDE keeps auto-activating the workspace root `.venv`, reopen the `egoSandbox` folder directly or keep `python.terminal.activateEnvironment` disabled

## Python Version

The current backend scaffold supports Python 3.9+.

## Routes

- `GET /health`
- `GET /api/bootstrap`
- `GET /api/chat/contacts`
- `GET /api/chat/sessions/{npc_id}`
- `GET /api/chat/sessions/{npc_id}/poll`
- `POST /api/chat/sessions/{npc_id}/messages`
- `POST /api/chat/sessions/{npc_id}/messages/stream`
- `GET /api/channel/posts`
- `POST /api/channel/posts/{post_id}/reactions`
- `POST /api/channel/posts/{post_id}/greet`

## Infra Scaffold

This backend now includes:

- Async PostgreSQL engine via SQLAlchemy
- Redis client for cache / scheduler / queue backing
- ARQ worker scaffold for background jobs
- Alembic migration scaffold and initial infra tables
- Health check with dependency-level status for Postgres / Redis / queue

## Initial Tables

- `user_sessions`
- `npc_states`
- `conversation_messages`
- `scheduled_jobs`
