# Backend architecture areas

Implemented foundation: async PostgreSQL `db`/`models`/`alembic`; validated `schemas`; auth, farm, and conversation `repositories`/`services`; email/password API; bounded file-based memory; a separate best-effort reviewer; and mobile-first chat. Refresh tokens are rotated, stored only as hashes, and held in HttpOnly cookies for the web app.

Next backend areas: document processing/RAG, web and weather integrations, live voice, and a shared production session/cache backend for multiple API workers.

Private records carry a tenant ID. Composite foreign keys constrain farm, conversation, message, and document references to the same tenant. API access derives the tenant from the authenticated session and filters all tenant-owned reads and writes. Conversation history is stored in PostgreSQL. Persistent assistant memory is stored in private server-side `USER.md` and `MEMORY.md` files, never in PostgreSQL. An active conversation keeps the prompt snapshot loaded at its start; the next session loads any file changes.
