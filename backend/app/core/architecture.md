# Backend architecture areas

Implemented foundation: async PostgreSQL `db`/`models`/`alembic`; validated `schemas`; auth, farm, conversation, and document `repositories`/`services`; email/password API; bounded file-based memory; a separate best-effort reviewer; hybrid RAG; model-driven web search/extraction; and mobile-first chat. Refresh tokens are rotated, stored only as hashes, and held in HttpOnly cookies for the web app.

Next backend areas: scanned-document OCR, local-crop validation and disease-image inference, live voice, and shared production session/cache storage for multiple API workers.

Private records carry a tenant ID. Composite foreign keys constrain farm, conversation, message, and document references to the same tenant. API access derives the tenant from the authenticated session and filters all tenant-owned reads and writes. Conversation history, document metadata/chunks, and citations are stored in PostgreSQL; assistant memory is stored separately in private server-side `USER.md` and `MEMORY.md` files. Document retrieval combines pgvector and PostgreSQL full text search and returns source metadata with each chunk. Web search produces candidates and page extraction runs only for validated selected URLs. An active conversation keeps the prompt memory snapshot loaded at its start; the next session loads file changes.
