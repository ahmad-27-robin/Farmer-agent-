# Development handoff for the next chat

Start by reading this file. The repository contains uncommitted user/project work. **Do not reset, clean, or discard it. Do not inspect, print, copy, or commit `.env` secrets.**

## Product decisions

- Mobile-first farming assistant; no farmer-entered crop/field catalogs. Farmers talk/type naturally and share documents/photos.
- Email/password auth, explicit tenant isolation, no Supabase or Google auth. The model never receives unrestricted SQL or arbitrary filesystem paths.
- Memory is two private server-side files, never a PostgreSQL `memories` table: `USER.md` per user (1,375 chars), `MEMORY.md` per tenant workspace (2,200 chars). Conversation history is stored/searchable separately in PostgreSQL. Existing chat sessions keep their starting snapshot; file changes appear in the next session.
- Do not add a weather tool. The current farming-agent instruction may still mention weather; remove it before product release.
- The user wants a local/self-hosted Hugging Face leaf classifier. Use `ixrbhii/multicrop-disease-models`, pinned to revision `ac1536cdd3290ba5ab3b6d9c8149638500434e52`. It is ConvNeXt-Small, not a ViT: two crop detectors and per-crop classifiers. Do not download the full 4.35 GB repository. Lazily cache the two detectors and selected crop model.
- The model card’s initial routing rules are: new detector overrides for added crops at >=0.80; crop confidence <0.60 abstains; condition confidence <0.45 abstains. Validate these on local field photos. Wheat/cotton are not in this model; unsupported crops must abstain. Mulberry predicts varieties, not diseases. Credit the repository under CC-BY-4.0.
- The image goes to the private vision service; do not send raw image bytes to OpenAI. The chat model may explain structured model output and consult RAG/web evidence. Never turn a model prediction into a confirmed farm fact or memory.

## Current app and database

- Project path: `D:\artificial intelligence\farmer-assistant`
- Docker PostgreSQL + pgvector is running. **Current applied migration is `0005_leaf_image_diagnosis` (head).** Do not drop/reset the database; it contains an existing user account.
- RAG is implemented: private library uploads, PDF/DOCX/TXT/Markdown text extraction, page-aware chunking, OpenAI text-embedding-3-small embeddings, pgvector + full-text hybrid retrieval, tenant/scope filters, citations, document status worker, and a mobile document library. Scanned PDFs currently fail with an OCR-needed status; OCR is not implemented.
- File-based memory is implemented separately from the database. Web research uses Tavily search/extract adapters and a streamed research UI. The `TAVILY_API_KEY` value may be blank; `.env` is secret and must not be read or printed.
- Auth, conversation history, memory tools/reviewer, RAG, web research, vision screening, and browser voice are implemented. The existing OCR limitation remains: scanned documents are marked as needing OCR and are not OCR-processed.

## Vision screening — implemented

Files/changes already present:

- `vision_service/app.py` and `vision_service/model_runtime.py`: internal prediction HTTP endpoint, lazy detector/crop model loading, pinned HF revision, SHA-256 checks from `index.json`, 224 RGB preprocessing, detector routing, and uncertainty statuses.
- `vision_service/Dockerfile` and `vision_service/requirements.txt`: CPU PyTorch image; model cache intended for a persistent volume.
- `compose.yaml`: optional `vision` profile, persistent cache volume, localhost-only port `8101`.
- Authenticated image upload, up to three JPEG/PNG/WebP attachments, current-turn-only `diagnose_leaf`, diagnosis persistence, and attachment/diagnosis history responses are wired end-to-end.
- Migration `0005_leaf_image_diagnosis` is applied. It adds `documents.asset_type`, `message_attachments`, and `image_diagnoses`.
- The vision runtime uses CPU, pinned HF revision `ac1536cdd3290ba5ab3b6d9c8149638500434e52`, index SHA-256 checks, model-card preprocessing, and lazy two-detector/one-crop-classifier loading. The detector and disease abstention thresholds remain initial, uncalibrated thresholds.
- Exact crop routing was checked against the pinned configs. Aliases include `Castard_apple` → `Custard_apple` and `pomegranate` → `pomrgranet`; Mulberry is variety-only, and added detector crops without disease classifiers return unsupported.
- `diagnose_leaf` accepts a 1-based index for images attached to the current user message only. The model never receives a filesystem path or arbitrary document ID.

The mobile-first chat supports photo preview/removal, streamed screening progress, diagnosis cards, and historical attachments/results. The vision service is built and healthy. A Tomato sample smoke test succeeded after fetching only the two detectors and Tomato classifier; do not download the full model repository.

## Live voice — implemented

- The chat **Talk** action uses browser WebRTC with the GPT-Live model configured by `OPENAI_LIVE_MODEL` (default `gpt-live-1.2`). FastAPI creates sessions with the existing server-side `OPENAI_API_KEY`; no OpenAI key is sent to the browser.
- A Live sideband channel handles the `ask_farmer_assistant` function. Each call revalidates the user's auth session and conversation, then passes the transcript through the existing FarmerAgent and tenant-scoped services. Voice user messages are persisted as text with `input_type='voice'`; this application does not store microphone audio.
- During a call, the **Add photo** action accepts up to three JPEG/PNG/WebP photos. The backend keeps server-bound photo references, gives the model only 1-based indices, routes image bytes through the private VisionServiceClient, links used photos and diagnoses to voice messages, and removes unused uploads when the call ends.
- Active sideband connections are held in API-process memory. Local development uses one FastAPI worker. For multi-worker deployment, add session affinity or move active session ownership to a shared control service before scaling.
- Phone microphone access requires HTTPS; localhost works for desktop browser development. The OpenAI project must have access to the configured Live model.

## Validation status

- After voice-photo integration, `docker compose config --quiet`, `alembic check`, Python compile, full `pytest` (42 passed), and frontend `npm run build` passed. The Live session/tool flow is covered with mocked tests; a real provider session still needs an enabled Live model and a user microphone/browser test.
- The sideband reader uses the SDK's reconnecting async iterator with an extended WebSocket ping timeout. Recoverable 1011 keepalive disconnects retry automatically before the session reports a terminal failure.
- Keep weather out of assistant tools and scope. Preserve the OCR-needed status for scanned documents.

## Local commands

From PowerShell at the project root:

```powershell
cd "D:\artificial intelligence\farmer-assistant"
.\.venv\Scripts\Activate.ps1
docker compose up -d db
python -m alembic -c backend\alembic.ini upgrade head
uvicorn app.main:app --reload --app-dir backend
```

To start local leaf-photo screening:

```powershell
docker compose --profile vision up -d --build vision
```

The local Windows API should call `http://127.0.0.1:8101`; only the API can use the vision-service token. If the API later runs inside Compose, use `http://vision:8101`. The model weights should be cached in the persistent volume, not in Git.
