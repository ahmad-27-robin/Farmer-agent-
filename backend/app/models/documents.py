import uuid
from datetime import datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    literal_column,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin

EMBEDDING_DIMENSIONS = 1536


class Document(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "documents"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_documents_tenant_id_id"),
        UniqueConstraint("tenant_id", "conversation_id", "id", name="uq_documents_tenant_conversation_id_id"),
        UniqueConstraint("tenant_id", "storage_key", name="uq_documents_tenant_storage_key"),
        ForeignKeyConstraint(
            ["tenant_id", "uploaded_by_user_id"],
            ["tenant_memberships.tenant_id", "tenant_memberships.user_id"],
            ondelete="RESTRICT",
            name="fk_documents_uploader_membership",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "conversation_id"],
            ["conversations.tenant_id", "conversations.id"],
            ondelete="CASCADE",
            name="fk_documents_conversation_same_tenant",
        ),
        CheckConstraint("scope IN ('conversation', 'library')", name="valid_scope"),
        CheckConstraint("asset_type IN ('document', 'image')", name="valid_asset_type"),
        CheckConstraint(
            "asset_type = 'document' OR scope = 'conversation'",
            name="image_must_be_conversation_scoped",
        ),
        CheckConstraint(
            "(scope = 'conversation' AND conversation_id IS NOT NULL) OR "
            "(scope = 'library' AND conversation_id IS NULL)",
            name="scope_conversation_consistency",
        ),
        CheckConstraint(
            "processing_status IN ('uploaded', 'processing', 'ready', 'failed')",
            name="valid_processing_status",
        ),
        CheckConstraint("size_bytes > 0", name="positive_size"),
        Index("ix_documents_tenant_scope_status", "tenant_id", "scope", "processing_status"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    uploaded_by_user_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    conversation_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True))
    scope: Mapped[str] = mapped_column(String(16), nullable=False)
    asset_type: Mapped[str] = mapped_column(String(16), nullable=False, server_default="document")
    filename: Mapped[str] = mapped_column(String(500), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(1000), nullable=False)
    content_type: Mapped[str] = mapped_column(String(160), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sha256: Mapped[str | None] = mapped_column(String(64))
    processing_status: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default="uploaded"
    )
    detected_language: Mapped[str | None] = mapped_column(String(16))
    processing_error: Mapped[str | None] = mapped_column(Text)


class DocumentChunk(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "document_chunks"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "document_id"],
            ["documents.tenant_id", "documents.id"],
            ondelete="CASCADE",
            name="fk_document_chunks_document_same_tenant",
        ),
        UniqueConstraint("tenant_id", "document_id", "chunk_index", name="uq_document_chunks_position"),
        Index("ix_document_chunks_tenant_document", "tenant_id", "document_id"),
        Index(
            "ix_document_chunks_content_fts",
            func.to_tsvector(literal_column("'simple'"), literal_column("content")),
            postgresql_using="gin",
        ),
        Index(
            "ix_document_chunks_embedding_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
        CheckConstraint("chunk_index >= 0", name="nonnegative_chunk_index"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    document_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    page_number: Mapped[int | None] = mapped_column(Integer)
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBEDDING_DIMENSIONS), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
