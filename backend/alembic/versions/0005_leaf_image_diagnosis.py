"""Add image attachment links and traceable leaf-diagnosis results.

Revision ID: 0005_leaf_image_diagnosis
Revises: 0004_document_hybrid_search
Create Date: 2026-12-28
"""

from typing import Sequence, Union

from alembic import op

revision: str = "0005_leaf_image_diagnosis"
down_revision: Union[str, None] = "0004_document_hybrid_search"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE documents ADD COLUMN asset_type VARCHAR(16) "
        "DEFAULT 'document' NOT NULL"
    )
    op.execute(
        "ALTER TABLE documents ADD CONSTRAINT ck_documents_valid_asset_type "
        "CHECK (asset_type IN ('document', 'image'))"
    )
    op.execute(
        "ALTER TABLE documents ADD CONSTRAINT ck_documents_image_must_be_conversation_scoped "
        "CHECK (asset_type = 'document' OR scope = 'conversation')"
    )
    op.execute(
        "ALTER TABLE documents ADD CONSTRAINT uq_documents_tenant_conversation_id_id "
        "UNIQUE (tenant_id, conversation_id, id)"
    )
    op.execute(
        "ALTER TABLE messages ADD CONSTRAINT uq_messages_tenant_conversation_id_id "
        "UNIQUE (tenant_id, conversation_id, id)"
    )

    op.execute(
        """
        CREATE TABLE message_attachments (
            tenant_id UUID NOT NULL,
            conversation_id UUID NOT NULL,
            message_id UUID NOT NULL,
            document_id UUID NOT NULL,
            attachment_order INTEGER DEFAULT 0 NOT NULL,
            created_at TIMESTAMPTZ DEFAULT now() NOT NULL,
            CONSTRAINT pk_message_attachments PRIMARY KEY (tenant_id, message_id, document_id),
            CONSTRAINT fk_message_attachments_message_same_conversation
                FOREIGN KEY (tenant_id, conversation_id, message_id)
                REFERENCES messages (tenant_id, conversation_id, id) ON DELETE CASCADE,
            CONSTRAINT fk_message_attachments_image_same_conversation
                FOREIGN KEY (tenant_id, conversation_id, document_id)
                REFERENCES documents (tenant_id, conversation_id, id) ON DELETE CASCADE,
            CONSTRAINT ck_message_attachments_nonnegative_attachment_order
                CHECK (attachment_order >= 0),
            CONSTRAINT uq_message_attachments_order
                UNIQUE (tenant_id, message_id, attachment_order),
            CONSTRAINT fk_message_attachments_tenant_id_tenants
                FOREIGN KEY (tenant_id) REFERENCES tenants (id) ON DELETE CASCADE
        )
        """
    )
    op.execute(
        "CREATE INDEX ix_message_attachments_tenant_message "
        "ON message_attachments (tenant_id, message_id)"
    )

    op.execute(
        """
        CREATE TABLE image_diagnoses (
            tenant_id UUID NOT NULL,
            conversation_id UUID NOT NULL,
            user_message_id UUID NOT NULL,
            assistant_message_id UUID NOT NULL,
            document_id UUID NOT NULL,
            status VARCHAR(32) NOT NULL,
            crop_label VARCHAR(120),
            crop_confidence FLOAT,
            crop_candidates JSONB DEFAULT '[]' NOT NULL,
            predictions JSONB DEFAULT '[]' NOT NULL,
            result_message TEXT,
            model_repository VARCHAR(240) NOT NULL,
            model_revision VARCHAR(80) NOT NULL,
            crop_detector VARCHAR(16),
            crop_model_used VARCHAR(120),
            inference_ms INTEGER,
            id UUID NOT NULL,
            created_at TIMESTAMPTZ DEFAULT now() NOT NULL,
            CONSTRAINT pk_image_diagnoses PRIMARY KEY (id),
            CONSTRAINT fk_image_diagnoses_user_message_same_conversation
                FOREIGN KEY (tenant_id, conversation_id, user_message_id)
                REFERENCES messages (tenant_id, conversation_id, id) ON DELETE CASCADE,
            CONSTRAINT fk_image_diagnoses_assistant_message_same_conversation
                FOREIGN KEY (tenant_id, conversation_id, assistant_message_id)
                REFERENCES messages (tenant_id, conversation_id, id) ON DELETE CASCADE,
            CONSTRAINT fk_image_diagnoses_image_same_conversation
                FOREIGN KEY (tenant_id, conversation_id, document_id)
                REFERENCES documents (tenant_id, conversation_id, id) ON DELETE CASCADE,
            CONSTRAINT ck_image_diagnoses_valid_status
                CHECK (status IN ('screened', 'uncertain_crop', 'uncertain_condition', 'unsupported_crop', 'failed')),
            CONSTRAINT ck_image_diagnoses_valid_crop_confidence
                CHECK (crop_confidence IS NULL OR (crop_confidence >= 0 AND crop_confidence <= 1)),
            CONSTRAINT ck_image_diagnoses_valid_inference_ms
                CHECK (inference_ms IS NULL OR inference_ms >= 0),
            CONSTRAINT fk_image_diagnoses_tenant_id_tenants
                FOREIGN KEY (tenant_id) REFERENCES tenants (id) ON DELETE CASCADE
        )
        """
    )
    op.execute(
        "CREATE INDEX ix_image_diagnoses_tenant_conversation "
        "ON image_diagnoses (tenant_id, conversation_id, created_at)"
    )


def downgrade() -> None:
    op.drop_table("image_diagnoses")
    op.drop_table("message_attachments")
    op.execute("ALTER TABLE messages DROP CONSTRAINT uq_messages_tenant_conversation_id_id")
    op.execute("ALTER TABLE documents DROP CONSTRAINT uq_documents_tenant_conversation_id_id")
    op.execute("ALTER TABLE documents DROP CONSTRAINT ck_documents_image_must_be_conversation_scoped")
    op.execute("ALTER TABLE documents DROP CONSTRAINT ck_documents_valid_asset_type")
    op.execute("ALTER TABLE documents DROP COLUMN asset_type")
