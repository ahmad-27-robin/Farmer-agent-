"""Move persistent assistant memory out of PostgreSQL into private memory files.

Revision ID: 0003_file_based_memory
Revises: 0002_user_sessions
Create Date: 2026-12-28
"""

from typing import Sequence, Union

from alembic import op

revision: str = "0003_file_based_memory"
down_revision: Union[str, None] = "0002_user_sessions"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_table("memories")
    op.execute(
        "CREATE INDEX ix_messages_content_fts ON messages "
        "USING gin (to_tsvector('simple', content))"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_messages_content_fts")
    op.execute(
        """
        CREATE TABLE memories (
            tenant_id UUID NOT NULL,
            created_by_user_id UUID NOT NULL,
            source_message_id UUID,
            source_document_id UUID,
            category VARCHAR(24) NOT NULL,
            content TEXT NOT NULL,
            status VARCHAR(16) DEFAULT 'active' NOT NULL,
            expires_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ DEFAULT now() NOT NULL,
            updated_at TIMESTAMPTZ DEFAULT now() NOT NULL,
            id UUID NOT NULL,
            CONSTRAINT pk_memories PRIMARY KEY (id),
            CONSTRAINT fk_memories_creator_membership
                FOREIGN KEY (tenant_id, created_by_user_id)
                REFERENCES tenant_memberships (tenant_id, user_id) ON DELETE RESTRICT,
            CONSTRAINT fk_memories_message_same_tenant
                FOREIGN KEY (tenant_id, source_message_id)
                REFERENCES messages (tenant_id, id) ON DELETE RESTRICT,
            CONSTRAINT fk_memories_document_same_tenant
                FOREIGN KEY (tenant_id, source_document_id)
                REFERENCES documents (tenant_id, id) ON DELETE RESTRICT,
            CONSTRAINT ck_memories_valid_category
                CHECK (category IN ('preference', 'farm_fact', 'location', 'other')),
            CONSTRAINT ck_memories_valid_status
                CHECK (status IN ('active', 'superseded', 'deleted')),
            CONSTRAINT fk_memories_tenant_id_tenants
                FOREIGN KEY (tenant_id) REFERENCES tenants (id) ON DELETE CASCADE
        )
        """
    )
    op.execute(
        "CREATE INDEX ix_memories_tenant_status_category "
        "ON memories (tenant_id, status, category)"
    )
