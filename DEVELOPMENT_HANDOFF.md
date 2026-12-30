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
- Docker PostgreSQL + pgvector is running. **Current applied migration is `0004_document_hybrid_search`**; migration `0005_leaf_image_diagnosis` exists but has not been applied. Do not drop/reset the database; it contains an existing user account.
- RAG is implemented: private library uploads, PDF/DOCX/TXT/Markdown text extraction, page-aware chunking, OpenAI text-embedding-3-small embeddings, pgvector + full-text hybrid retrieval, tenant/scope filters, citations, document status worker, and a mobile document library. Scanned PDFs currently fail with an OCR-needed status; OCR is not implemented.
- File-based memory is implemented separately from the database. Web research uses Tavily search/extract adapters and a streamed research UI. The `TAVILY_API_KEY` value may be blank; `.env` is secret and must not be read or printed.
- Auth, conversation history, memory tools/reviewer, RAG, and web research existed before the vision work. Their last full test/build run passed before this vision slice began.

## Vision implementation already started — incomplete

Files/changes already present:

- `vision_service/app.py` and `vision_service/model_runtime.py`: internal prediction HTTP endpoint, lazy detector/crop model loading, pinned HF revision, SHA-256 checks from `index.json`, 224 RGB preprocessing, detector routing, and uncertainty statuses.
- `vision_service/Dockerfile` and `vision_service/requirements.txt`: CPU PyTorch image; model cache intended for a persistent volume.
- `compose.yaml`: optional `vision` profile, cache volume, localhost-only port `8101`.
- Main API settings, `VisionServiceClient`, and `VisionPrediction` schema.
- SQLAlchemy models for `MessageAttachment` and `ImageDiagnosis`; `Document.asset_type` added to the model. Migration 0005 adds the DB constraints/tables.
- `POST /api/v1/conversations/{conversation_id}/images` stores a private conversation-scoped leaf image.
- `diagnose_leaf` Agent tool and instruction text are present. `ChatMessageRequest` has an `attachment_ids` field.

**Not yet wired end-to-end:** `ConversationService.send_message` does not yet validate/link the image attachment IDs or pass attached image refs into `FarmerAgentContext`. It does not persist `ImageDiagnosis` rows or include diagnosis/attachment data in message responses. The frontend has no image picker/preview, attachment send, live diagnosis status, or diagnosis result card. The vision container has not been built and no model weights have been downloaded or tested. Avoid starting with a full-repository download.

## Next implementation steps

1. Re-open and clean the current in-progress files before extending them. Confirm `compose.yaml` has exactly one `vision` service and one `vision_model_cache`; `backend/app/models/documents.py` has one `asset_type` column and one each of its constraints/indexes; `backend/app/schemas/conversations.py` has one `attachment_ids` field. These files had duplicate lines during the interrupted edit and were being cleaned up.
2. Finish chat attachment handling: validate up to three image IDs against the current authenticated user, tenant, and conversation; insert `MessageAttachment` records; pass only those image refs to the agent; persist structured predictions in `image_diagnoses`; return attachments/diagnoses in chat history.
3. Finish `diagnose_leaf`: it accepts a 1-based index into the current message’s attached photos only, reads the private image through `DocumentStorage`, calls `VisionServiceClient`, emits progress/results, and returns the crop plus top-three condition candidates. It must not accept arbitrary file paths or arbitrary IDs.
4. Audit `vision_service/model_runtime.py` against the HF configs. Verify class labels/model-folder mapping (including `Castard_apple` -> `Custard_apple`, `pomegranate` -> `pomrgranet`), `config.kind == "disease"`, exact preprocessing, detector thresholds, unsupported crops, integrity hashes, and CPU model caching. Do not assume every detector label has a disease classifier.
5. Finish the mobile chat UI: select/preview/remove JPEG/PNG/WebP photo(s), send attachment IDs with chat text, show “identifying crop” progress, and display crop/condition/confidence/abstention results. No crop/field entry form.
6. Add tests for image type/size validation, ownership/tenant/conversation isolation, detector routing/thresholds, unsupported labels, model service failure, diagnosis persistence, and deletion. Mock inference in CI.
7. Validate startup: `docker compose config --quiet`, `python -m compileall`, `alembic upgrade head`, `alembic check`, full `pytest`, frontend build. Then optionally build the vision service and perform one real smoke test on a supported crop. First inference fetches only two detectors and one crop classifier (about 300 MB total, then about 100 MB for each additional crop); model cache persists in the Docker volume.
8. Update README with the vision startup/test commands and remove the weather wording from the agent scope. Note OCR limitation and that model thresholds need local validation.

## Local commands

From PowerShell at the project root:

```powershell
cd "D:\artificial intelligence\farmer-assistant"
.\.venv\Scripts\Activate.ps1
docker compose up -d db
python -m alembic -c backend\alembic.ini upgrade head
uvicorn app.main:app --reload --app-dir backend
```

For vision testing once the implementation is complete:

```powershell
docker compose --profile vision up -d --build vision
```

The local Windows API should call `http://127.0.0.1:8101`; only the API can use the vision-service token. If the API later runs inside Compose, use `http://vision:8101`. The model weights should be cached in the persistent volume, not in Git.
