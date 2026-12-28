# Farmer Assistant

A mobile-first farming assistant with a React + TypeScript PWA frontend and a FastAPI backend.

## Current scope

The tenant-aware PostgreSQL schema, Alembic migrations, email/password authentication, mobile-first chat, conversation search, and bounded file-based memory are in place. Document RAG, weather/web integrations, and live voice remain future implementation steps.

## Planned architecture

- `backend/app/api`: HTTP API routes and dependencies
- `backend/app/core`: configuration, security, logging, and shared errors
- `backend/app/db`: async SQLAlchemy engine, session factory, and declarative base
- `backend/app/models`: tenant, account, farm, chat, document, and job models
- `backend/alembic`: versioned database migrations
- `backend/app/api/dependencies.py`: authenticated user and tenant context for protected routes
- `backend/app/services` and `repositories`: auth, conversations, read-only history search, and tenant-scoped farm access
- `backend/app/services/memory_store.py`: bounded private `USER.md`/`MEMORY.md` files (not PostgreSQL rows)
- `backend/app/schemas`: API request and response schemas
- `backend/app/repositories`: persistence access layer
- `backend/app/services`: application business logic
- `backend/app/agent`: assistant instructions, orchestration, and validated tools
- `backend/app/integrations`: OpenAI, weather, and object-storage clients
- `frontend`: mobile-first React + TypeScript PWA

The system is multi-tenant: a tenant is a farmer workspace, users join through tenant memberships, and private records carry a tenant ID. Composite foreign keys prevent records from referencing another tenant's farm, conversation, message, or document. API services must still scope every read and write to the authenticated session. The model gets only bounded memory-edit and read-only prior-conversation search tools, never unrestricted SQL or filesystem access. Conversation history remains in PostgreSQL; `data/memory/<tenant>/USER.md` and `MEMORY.md` are private server-side files capped at 1,375 and 2,200 characters. `USER.md` is per user; `MEMORY.md` is workspace context. Session prompts load a snapshot; edits made mid-session appear in the tool's live result and are loaded into the next session. A separate best-effort reviewer runs after every fourth user turn, after the reply is sent.

## Local setup

### Backend

From the repository root in PowerShell:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r backend\requirements.txt
Copy-Item .env.example .env
docker compose up -d db
.\.venv\Scripts\alembic.exe -c backend\alembic.ini upgrade head
uvicorn app.main:app --reload --app-dir backend
```

The database URL and PostgreSQL password in `.env` must match. The example values are local-development credentials only; use a strong, private password before exposing the database outside your machine.

The local PostgreSQL container includes the `pgvector` extension. The API liveness endpoint is `http://127.0.0.1:8000/health`, database readiness is `http://127.0.0.1:8000/health/ready`, and interactive API docs are at `http://127.0.0.1:8000/docs`.

Authentication endpoints are `POST /api/v1/auth/register`, `POST /api/v1/auth/login`, `POST /api/v1/auth/refresh`, `POST /api/v1/auth/logout`, and `GET /api/v1/auth/me`. Chat endpoints are `POST/GET /api/v1/conversations`, `GET /api/v1/conversations/{id}/messages`, and `POST /api/v1/conversations/{id}/messages`. `GET /api/v1/memory` shows the current files; `DELETE /api/v1/memory/user` and `/memory/memory` clear one. The browser refresh token is an HttpOnly cookie; the short-lived access token is held in frontend memory. Set `OPENAI_API_KEY` to enable model responses and a unique `JWT_SECRET_KEY` before deployment. The memory reviewer is best-effort and does not delay the chat reply.

Run the backend tests against the local development database with `pytest` from the repository root. The tests create temporary accounts and conversations and remove their data after each test.

To stop PostgreSQL while retaining its local data, run `docker compose down`. To delete the local database volume as well, run `docker compose down -v` (this permanently deletes that local database data).

### Frontend

```powershell
cd frontend
npm install
npm run dev
```

Use the Vite network URL to open the development frontend from another device on the same network. Vite proxies `/api` to FastAPI so the refresh cookie remains same-origin in the browser. For phone testing, add the exact Vite network origin (for example, `http://192.168.1.20:5173`) to `FRONTEND_ORIGINS` in `.env`, and restart the API. Microphone access on a phone generally requires HTTPS; we will configure a secure test route when implementing voice.

## Configuration

Copy `.env.example` to `.env` for local settings. Never commit `.env`, credentials, API keys, or the virtual environment.

## GitHub

This project is initialized as a local Git repository on branch `main`. After creating an empty GitHub repository, open PowerShell in this project folder and run:

```powershell
git config user.name "Your GitHub display name"
git config user.email "Your verified GitHub email"
git remote add origin https://github.com/YOUR-USERNAME/farmer-assistant.git
git add .
git commit -m "Initial farmer assistant scaffold"
git push -u origin main
```

The `git config` commands above set identity only for this repository. Replace the example username and use the repository URL GitHub gives you. Git will prompt you to authenticate on the first push if needed.
