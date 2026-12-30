import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.mixins import UUIDPrimaryKeyMixin


class MessageAttachment(Base):
    __tablename__ = "message_attachments"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "conversation_id", "message_id"],
            ["messages.tenant_id", "messages.conversation_id", "messages.id"],
            ondelete="CASCADE",
            name="fk_message_attachments_message_same_conversation",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "conversation_id", "document_id"],
            ["documents.tenant_id", "documents.conversation_id", "documents.id"],
            ondelete="CASCADE",
            name="fk_message_attachments_image_same_conversation",
        ),
        CheckConstraint("attachment_order >= 0", name="nonnegative_attachment_order"),
        UniqueConstraint("tenant_id", "message_id", "attachment_order", name="uq_message_attachments_order"),
        Index("ix_message_attachments_tenant_message", "tenant_id", "message_id"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), primary_key=True
    )
    conversation_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    message_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    document_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    attachment_order: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class ImageDiagnosis(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "image_diagnoses"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "conversation_id", "user_message_id"],
            ["messages.tenant_id", "messages.conversation_id", "messages.id"],
            ondelete="CASCADE",
            name="fk_image_diagnoses_user_message_same_conversation",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "conversation_id", "assistant_message_id"],
            ["messages.tenant_id", "messages.conversation_id", "messages.id"],
            ondelete="CASCADE",
            name="fk_image_diagnoses_assistant_message_same_conversation",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "conversation_id", "document_id"],
            ["documents.tenant_id", "documents.conversation_id", "documents.id"],
            ondelete="CASCADE",
            name="fk_image_diagnoses_image_same_conversation",
        ),
        CheckConstraint(
            "status IN ('screened', 'uncertain_crop', 'uncertain_condition', 'unsupported_crop', 'failed')",
            name="valid_status",
        ),
        CheckConstraint(
            "crop_confidence IS NULL OR (crop_confidence >= 0 AND crop_confidence <= 1)",
            name="valid_crop_confidence",
        ),
        CheckConstraint("inference_ms IS NULL OR inference_ms >= 0", name="valid_inference_ms"),
        Index("ix_image_diagnoses_tenant_conversation", "tenant_id", "conversation_id", "created_at"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    conversation_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    user_message_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    assistant_message_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    document_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    crop_label: Mapped[str | None] = mapped_column(String(120))
    crop_confidence: Mapped[float | None] = mapped_column(Float)
    crop_candidates: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, nullable=False, server_default="[]"
    )
    predictions: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, nullable=False, server_default="[]"
    )
    result_message: Mapped[str | None] = mapped_column(Text)
    model_repository: Mapped[str] = mapped_column(String(240), nullable=False)
    model_revision: Mapped[str] = mapped_column(String(80), nullable=False)
    crop_detector: Mapped[str | None] = mapped_column(String(16))
    crop_model_used: Mapped[str | None] = mapped_column(String(120))
    inference_ms: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
