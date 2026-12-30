# Farmer Assistant

A mobile-first farming assistant with a React + TypeScript PWA frontend and a FastAPI backend.

For the approved product decisions, current database revision, and local setup details, see [`DEVELOPMENT_HANDOFF.md`](DEVELOPMENT_HANDOFF.md).

## Current scope

The tenant-aware PostgreSQL schema, Alembic migrations, email/password authentication, mobile-first chat, conversation search, bounded file-based memory, Tavily web search/extraction, document RAG, leaf-photo screening, and live voice chat are in place.

## Planned architecture

- `backend/app/api`: HTTP API routes and dependencies
- `backend/app/core`: configuration, security, logging, and shared errors
- `backend/app/db`: async SQLAlchemy engine, session factory, and declarative base
- `backend/app/models`: tenant, account, farm, chat, document, and job models
- `backend/alembic`: versioned database migrations
- `backend/app/api/dependencies.py`: authenticated user and tenant context for protected routes
- `backend/app/services` and `repositories`: auth, conversations, document ingest, hybrid document retrieval, read-only history search, and tenant-scoped farm access
- `backend/app/services/memory_store.py`: bounded private `USER.md`/`MEMORY.md` files (not PostgreSQL rows)
- `backend/app/schemas`: API request and response schemas
- `backend/app/repositories`: persistence access layer
- `backend/app/services`: application business logic
- `backend/app/agent`: assistant instructions, orchestration, and validated tools
- `backend/app/integrations`: OpenAI, Tavily search/extract, and private document storage
- `backend/app/workers`: persistent PostgreSQL-backed document-ingestion worker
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

Document uploads are private to the signed-in tenant and stored under the ignored local `data/uploads/` folder. Library-scope documents are available to any chat in that workspace. Supported formats are PDF with selectable text, DOCX, TXT, and Markdown; scanned PDFs are marked failed with an OCR-needed message. The worker extracts page-aware text, chunks it, embeds it with `EMBEDDING_MODEL` (`text-embedding-3-small`, 1536 dimensions), and stores chunks/embeddings in PostgreSQL/pgvector. Chat retrieval combines vector similarity and PostgreSQL full-text search, filters by tenant and document scope, and includes filename/page citations. Extracted document text and retrieved passages are sent to OpenAI for embeddings/chat; the original uploaded file remains in private local storage.

### Local leaf-photo screening

The leaf classifier runs in an optional, private CPU service. With Docker Desktop running, start it from the repository root:

```powershell
docker compose config --quiet
docker compose --profile vision up -d --build vision
Invoke-RestMethod http://127.0.0.1:8101/health
```

The local API calls `http://127.0.0.1:8101` and authenticates internally; the service port is bound to localhost only. The local API and Compose vision service have matching development-token defaults. For deployment, set the same private `VISION_SERVICE_TOKEN` for both services and keep the vision service on a private network.

The first diagnosis downloads only the two crop detectors and the selected crop classifier (roughly 300 MB total). Additional crop classifiers are fetched on demand and cached in the persistent `vision_model_cache` Docker volume. Do not download the full 4.35 GB repository. Model files are pinned to `ixrbhii/multicrop-disease-models` revision `ac1536cdd3290ba5ab3b6d9c8149638500434e52` and checked against the repository SHA-256 index. The model is licensed CC-BY-4.0; credit “Multi-crop disease models, IXR (agritechixr)” and the training datasets.

Use the chat photo button to attach up to three JPEG, PNG, or WebP leaf photos. The assistant streams screening progress and stores the visual screening result alongside the messages. Scores and thresholds are initial routing guidance, not calibrated probabilities or confirmed diagnoses; validate them against local field photos and consult local agricultural expertise. The model has no wheat or cotton classifier, and Mulberry’s model predicts varieties rather than disease. Unsupported crops and uncertain results are reported as abstentions.

For mocked inference and endpoint tests, install the vision runtime dependencies in the project environment, then run the suite:

```powershell
pip install -r vision_service\requirements.txt
pytest
```

To exercise real inference, start the service as above and send a supported-crop leaf photo through chat. The model cache volume retains downloaded model files between restarts. To stop only the optional service while retaining its cache, run `docker compose --profile vision stop vision`.

### Live voice chat

The **Talk** button starts a GPT-Live WebRTC session from the active conversation. The browser sends microphone audio directly over WebRTC; FastAPI creates the session with the server-side `OPENAI_API_KEY` and attaches a private sideband tool channel. Farming questions are delegated to the existing Farmer Assistant workflow, so document search, conversation history, memory, and tenant authorization remain backend-controlled. Voice turns routed to the assistant are saved as text messages with `input_type=voice`; this app does not store raw microphone audio.

During a live call, **Add photo** accepts up to three JPEG, PNG, or WebP images. The browser uploads each image to the authenticated, conversation-scoped image endpoint. The voice session exposes only server-assigned 1-based photo numbers to the model; image bytes stay in private storage and go only to the local vision service when the backend diagnoses them. Used photos and screening results appear in chat history; unused voice-call uploads are removed when the session closes.

Voice uses the `OPENAI_LIVE_MODEL` setting (default `gpt-live-1.2`) and the configured `OPENAI_CHAT_MODEL` for delegated farming work. The OpenAI project must have access to the selected Live model. Voice sessions are owned by the authenticated user and current conversation. Use one FastAPI worker for local development because the sideband connection is held by the worker that created it.

In a desktop browser on `localhost`, microphone permission works on the local HTTP origin. Accessing the frontend from a phone over the network requires HTTPS for microphone access. Start FastAPI and Vite as described above, open a conversation, select **Talk**, grant microphone permission, and use **End voice chat** to close the session. The chat panel shows live status and captions; the model's backend answers are saved in chat history.

Authentication endpoints are `POST /api/v1/auth/register`, `POST /api/v1/auth/login`, `POST /api/v1/auth/refresh`, `POST /api/v1/auth/logout`, and `GET /api/v1/auth/me`. Chat endpoints are `POST/GET /api/v1/conversations`, `GET /api/v1/conversations/{id}/messages`, and `POST /api/v1/conversations/{id}/messages` (or `/messages/stream` for live research activity). Document endpoints are `POST/GET /api/v1/documents`, `GET/DELETE /api/v1/documents/{id}`, `GET /api/v1/documents/{id}/file`, and `POST /api/v1/documents/{id}/retry`. `GET /api/v1/memory` shows the current files; `DELETE /api/v1/memory/user` and `/memory/memory` clear one. The browser refresh token is an HttpOnly cookie; the short-lived access token is held in frontend memory. Set `OPENAI_API_KEY` to enable chat/embeddings, `TAVILY_API_KEY` to enable web research, and a unique `JWT_SECRET_KEY` before deployment. Web research uses separate provider adapters, limits a reply to three searches, five extracted pages, and 18,000 characters, and saves citations with assistant messages. The memory reviewer is best-effort and does not delay the chat reply.

To enable web research, create a Tavily API key at [app.tavily.com](https://app.tavily.com), add `TAVILY_API_KEY=your-key` to the ignored local `.env`, and restart FastAPI. Optionally set `TAVILY_SEARCH_COUNTRY` for result ranking. The model sees search candidates first; extracted page text is returned only for selected, validated public HTTPS URLs. Search snippets alone are not treated as evidence for a sourced answer.

Run the backend tests against the local development database with `pytest` from the repository root. The tests create temporary accounts and conversations and remove their data after each test.

To stop PostgreSQL while retaining its local data, run `docker compose down`. To delete the local database volume as well, run `docker compose down -v` (this permanently deletes that local database data).

### Frontend

```powershell
cd frontend
npm install
npm run dev
```

Use the Vite network URL to open the development frontend from another device on the same network. Vite proxies `/api` to FastAPI so the refresh cookie remains same-origin in the browser. For phone testing, add the exact frontend origin to `FRONTEND_ORIGINS` in `.env` and restart the API. Phone microphone access requires HTTPS; localhost is permitted for desktop development.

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
