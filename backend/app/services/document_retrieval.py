import uuid
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import AsyncSessionFactory
from app.repositories.document_search import RetrievedChunk, hybrid_search_chunks
from app.services.document_processing import embed_query

MAX_DOCUMENT_RESULTS = 5
MAX_DOCUMENT_CONTEXT_CHARACTERS = 8_000


@dataclass(frozen=True)
class DocumentEvidence:
    document_id: uuid.UUID
    filename: str
    page_number: int | None
    content: str
    score: float


async def retrieve_document_evidence(
    *,
    tenant_id: uuid.UUID,
    conversation_id: uuid.UUID,
    query: str,
    limit: int = MAX_DOCUMENT_RESULTS,
) -> list[DocumentEvidence]:
    normalized_query = " ".join(query.split())[:2_000]
    if len(normalized_query) < 2:
        return []

    vector = await embed_query(normalized_query)
    async with AsyncSessionFactory() as session:
        chunks = await hybrid_search_chunks(
            session,
            tenant_id=tenant_id,
            conversation_id=conversation_id,
            query=normalized_query,
            query_embedding=vector,
            limit=limit,
        )

    evidence: list[DocumentEvidence] = []
    total_chars = 0
    for chunk in chunks:
        remaining = MAX_DOCUMENT_CONTEXT_CHARACTERS - total_chars
        if remaining <= 0:
            break
        content = chunk.content[:remaining]
        evidence.append(
            DocumentEvidence(
                document_id=chunk.document_id,
                filename=chunk.filename,
                page_number=chunk.page_number,
                content=content,
                score=chunk.score,
            )
        )
        total_chars += len(content)
    return evidence
