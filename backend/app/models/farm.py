import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin


class Farm(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "farms"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_farms_tenant_id_id"),
        ForeignKeyConstraint(
            ["tenant_id", "created_by_user_id"],
            ["tenant_memberships.tenant_id", "tenant_memberships.user_id"],
            ondelete="RESTRICT",
            name="fk_farms_creator_membership",
        ),
        Index("ix_farms_tenant_id", "tenant_id"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    location_label: Mapped[str | None] = mapped_column(String(240))
    latitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    longitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    notes: Mapped[str | None] = mapped_column(Text)


class Field(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "fields"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_fields_tenant_id_id"),
        ForeignKeyConstraint(
            ["tenant_id", "farm_id"],
            ["farms.tenant_id", "farms.id"],
            ondelete="CASCADE",
            name="fk_fields_farm_same_tenant",
        ),
        CheckConstraint("area_value IS NULL OR area_value > 0", name="positive_area"),
        Index("ix_fields_tenant_farm", "tenant_id", "farm_id"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    farm_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    area_value: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    area_unit: Mapped[str | None] = mapped_column(String(24))
    notes: Mapped[str | None] = mapped_column(Text)


class CropRecord(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "crop_records"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_crop_records_tenant_id_id"),
        ForeignKeyConstraint(
            ["tenant_id", "field_id"],
            ["fields.tenant_id", "fields.id"],
            ondelete="CASCADE",
            name="fk_crop_records_field_same_tenant",
        ),
        CheckConstraint(
            "status IN ('planned', 'active', 'completed', 'cancelled')", name="valid_status"
        ),
        CheckConstraint(
            "harvested_on IS NULL OR planted_on IS NULL OR harvested_on >= planted_on",
            name="harvest_after_planting",
        ),
        Index("ix_crop_records_tenant_field", "tenant_id", "field_id"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    field_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    crop_name: Mapped[str] = mapped_column(String(120), nullable=False)
    variety: Mapped[str | None] = mapped_column(String(120))
    planted_on: Mapped[date | None] = mapped_column(Date)
    harvested_on: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(16), nullable=False, server_default="active")
    notes: Mapped[str | None] = mapped_column(Text)


class FarmEvent(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Reported/confirmed farm activity; recommendations are not farm events."""

    __tablename__ = "farm_events"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_farm_events_tenant_id_id"),
        ForeignKeyConstraint(
            ["tenant_id", "field_id"],
            ["fields.tenant_id", "fields.id"],
            ondelete="CASCADE",
            name="fk_farm_events_field_same_tenant",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "crop_record_id"],
            ["crop_records.tenant_id", "crop_records.id"],
            ondelete="RESTRICT",
            name="fk_farm_events_crop_same_tenant",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "source_message_id"],
            ["messages.tenant_id", "messages.id"],
            ondelete="RESTRICT",
            name="fk_farm_events_message_same_tenant",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "source_document_id"],
            ["documents.tenant_id", "documents.id"],
            ondelete="RESTRICT",
            name="fk_farm_events_document_same_tenant",
        ),
        CheckConstraint(
            "event_type IN ('fertilizer_application', 'irrigation', 'pest_observation', "
            "'planting', 'harvest', 'soil_test', 'other')",
            name="valid_event_type",
        ),
        CheckConstraint(
            "verification_status IN ('unverified', 'confirmed', 'rejected')",
            name="valid_verification_status",
        ),
        Index("ix_farm_events_tenant_field_occurred", "tenant_id", "field_id", "occurred_on"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    field_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    crop_record_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True))
    source_message_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True))
    source_document_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True))
    event_type: Mapped[str] = mapped_column(String(32), nullable=False)
    occurred_on: Mapped[date | None] = mapped_column(Date)
    verification_status: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default="unverified"
    )
    details: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, server_default="{}")
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
