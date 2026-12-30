import uuid
from dataclasses import dataclass

from sqlalchemy import func, literal_column, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.documents import Document, DocumentChunk

VECTOR_DISTANCE_CUTOFF = 0.78
RETRIEVAL_CANDIDATES = 10


@dataclass(frozen=True)
class RetrievedChunk:
    document_id: uuid.UUID
    filename: str
    content: str
    page_number: int | None
    score: float


async def hybrid_search_chunks(
    session: AsyncSession,
    *,
    tenant_id: uuid.UUID,
    conversation_id: uuid.UUID,
    query: str,
    query_embedding: list[float],
    limit: int = 5,
) -> list[RetrievedChunk]:
    scope_filter = or_(
        Document.scope == "library",
        (Document.scope == "conversation") & (Document.conversation_id == conversation_id),
    )
    base = (
        select(DocumentChunk, Document)
        .join(
            Document,
            (Document.tenant_id == DocumentChunk.tenant_id)
            & (Document.id == DocumentChunk.document_id),
        )
        .where(
            DocumentChunk.tenant_id == tenant_id,
            Document.tenant_id == tenant_id,
            Document.asset_type == "document",
            Document.processing_status == "ready",
            scope_filter,
        )
    )

    distance = DocumentChunk.embedding.cosine_distance(query_embedding)
    vector_result = await session.execute(
        base.add_columns(distance.label("distance"))
        .order_by(distance.asc())
        .limit(RETRIEVAL_CANDIDATES)
    )

    vector_ranks: dict[uuid.UUID, tuple[DocumentChunk, Document, float, float]] = {}
    for rank, row in enumerate(vector_result.all(), start=1):
        chunk, document, measured_distance = row
        measured_distance = float(measured_distance)
        if measured_distance <= VECTOR_DISTANCE_CUTOFF:
            vector_ranks[chunk.id] = (chunk, document, measured_distance, 1 / (60 + rank))

    config = literal_column("'simple'")
    document_vector = func.to_tsvector(config, DocumentChunk.content)
    query_vector = func.plainto_tsquery(config, query[:500])
    rank_score = func.ts_rank(document_vector, query_vector)
    text_result = await session.execute(
        base.add_columns(rank_score.label("rank_score"))
        .where(document_vector.op("@@")(query_vector))
        .order_by(rank_score.desc())
        .limit(RETRIEVAL_CANDIDATES)
    )

    merged: dict[uuid.UUID, tuple[DocumentChunk, Document, float]] = {}
    for rank, row in enumerate(text_result.all(), start=1):
        chunk, document, _rank_score = row
        text_contribution = 1 / (60 + rank)
        existing = merged.get(chunk.id)
        if existing:
            merged[chunk.id] = (chunk, document, existing[2] + text_contribution)
        else:
            merged[chunk.id] = (chunk, document, text_contribution)

    for rank, (chunk_id, (chunk, document, _distance, _vector_rrf)) in enumerate(
        sorted(vector_ranks.items(), key=lambda item: item[1][2]),
        start=1,
    ):
        existing = merged.get(chunk_id)
        vector_contribution = 1 / (60 + rank)
        if existing:
            merged[chunk_id] = (existing[0], existing[1], existing[2] + vector_contribution)
        else:
            merged[chunk_id] = (chunk, document, vector_contribution)

    selected = sorted(merged.values(), key=lambda item: item[2], reverse=True)[: max(1, min(limit, 5))]
    return [
        RetrievedChunk(
            document_id=document.id,
            filename=document.filename,
            content=chunk.content,
            page_number=chunk.page_number,
            score=score,
        )
        for chunk, document, score in selected
    ]
