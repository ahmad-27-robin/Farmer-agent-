# Farmer Assistant

A mobile-first farming assistant with a React + TypeScript PWA frontend and a FastAPI backend.

## Current scope

This repository is the application scaffold. Database models, migrations, authentication flows, AI tools, document processing, and integrations will be implemented in later steps.

## Planned architecture

- `backend/app/api`: HTTP API routes and dependencies
- `backend/app/core`: configuration, security, logging, and shared errors
- `backend/app/db`: database engine and session setup (to be implemented with the database milestone)
- `backend/app/models`: SQLAlchemy models (to be implemented with the database milestone)
- `backend/app/schemas`: API request and response schemas
- `backend/app/repositories`: persistence access layer
- `backend/app/services`: application business logic
- `backend/app/agent`: assistant instructions, orchestration, and validated tools
- `backend/app/integrations`: OpenAI, weather, and object-storage clients
- `backend/app/workers`: asynchronous document and memory jobs
- `frontend`: mobile-first React + TypeScript PWA

The system is designed for multiple farmers. Every private record and every tool operation will be scoped to the authenticated user (and, where applicable, their farm). The model will not receive unrestricted SQL access. Information extracted from conversations or documents will be treated as sourced, reviewable data—not automatically as confirmed farm activity.

## Local setup

### Backend

From the repository root in PowerShell:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r backend\requirements.txt
Copy-Item .env.example .env
uvicorn app.main:app --reload --app-dir backend
```

The initial API health endpoint is `http://127.0.0.1:8000/health` and interactive API docs are at `http://127.0.0.1:8000/docs`.

### Frontend

```powershell
cd frontend
npm install
npm run dev
```

Use the Vite network URL to open the development frontend from another device on the same network. Microphone access on a phone generally requires HTTPS; we will configure a secure test route when implementing voice.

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
