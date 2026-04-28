# EgoSandbox

EgoSandbox is a mobile-first Web MVP for an emergent virtual social sandbox.

## Structure

- `web/`: React + TypeScript + Vite frontend
- `server/`: FastAPI backend
- `EgoSandbox_Web_MVP_PRD.md`: product requirement document
- `EgoSandbox_MVP_开发任务拆解.md`: implementation breakdown

## Quick Start

### Web

```bash
cd web
npm install
npm run dev
```

### Server

```bash
cd server
docker compose up -d
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
cp .env.example .env
alembic upgrade head
uvicorn app.main:app --reload
```

In another terminal:

```bash
cd server
source .venv/bin/activate
arq app.worker.WorkerSettings
```

## Current Scope

This initial scaffold includes:

- A mobile-first app shell
- Chat list, chat detail, and channel feed mock pages
- A backend application skeleton with health, bootstrap, PostgreSQL, Redis, and worker scaffolding
