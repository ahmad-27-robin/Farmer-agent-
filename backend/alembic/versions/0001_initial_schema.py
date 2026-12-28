"""Create the initial tenant-aware application schema.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-27
"""

from typing import Sequence, Union

from alembic import op

revision: str = "0001_initial_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.execute(
        """
        CREATE TABLE tenants (
            name VARCHAR(160) NOT NULL,
            is_active BOOLEAN DEFAULT true NOT NULL,
            id UUID NOT NULL,
            created_at TIMESTAMPTZ DEFAULT now() NOT NULL,
            updated_at TIMESTAMPTZ DEFAULT now() NOT NULL,
            CONSTRAINT pk_tenants PRIMARY KEY (id)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE users (
            email VARCHAR(320) NOT NULL,
            email_normalized VARCHAR(320) NOT NULL,
            password_hash VARCHAR(255) NOT NULL,
            is_active BOOLEAN DEFAULT true NOT NULL,
            is_email_verified BOOLEAN DEFAULT false NOT NULL,
            last_login_at TIMESTAMPTZ,
            id UUID NOT NULL,
            created_at TIMESTAMPTZ DEFAULT now() NOT NULL,
            updated_at TIMESTAMPTZ DEFAULT now() NOT NULL,
            CONSTRAINT pk_users PRIMARY KEY (id),
            CONSTRAINT ck_users_email_normalized_lowercase
                CHECK (email_normalized = lower(email_normalized)),
            CONSTRAINT uq_users_email_normalized UNIQUE (email_normalized)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE tenant_memberships (
            tenant_id UUID NOT NULL,
            user_id UUID NOT NULL,
            role VARCHAR(16) DEFAULT 'member' NOT NULL,
            created_at TIMESTAMPTZ DEFAULT now() NOT NULL,
            CONSTRAINT pk_tenant_memberships PRIMARY KEY (tenant_id, user_id),
            CONSTRAINT ck_tenant_memberships_valid_role
                CHECK (role IN ('owner', 'admin', 'member')),
            CONSTRAINT fk_tenant_memberships_tenant_id_tenants
                FOREIGN KEY (tenant_id) REFERENCES tenants (id) ON DELETE CASCADE,
            CONSTRAINT fk_tenant_memberships_user_id_users
                FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
        )
        """
    )
    op.execute(
        """
        CREATE TABLE user_profiles (
            user_id UUID NOT NULL,
            display_name VARCHAR(120),
            preferred_language VARCHAR(8) DEFAULT 'en' NOT NULL,
            preferred_units VARCHAR(16) DEFAULT 'local' NOT NULL,
            timezone VARCHAR(64),
            created_at TIMESTAMPTZ DEFAULT now() NOT NULL,
            updated_at TIMESTAMPTZ DEFAULT now() NOT NULL,
            CONSTRAINT pk_user_profiles PRIMARY KEY (user_id),
            CONSTRAINT ck_user_profiles_supported_language
                CHECK (preferred_language IN ('en', 'ur')),
            CONSTRAINT ck_user_profiles_supported_units
                CHECK (preferred_units IN ('metric', 'imperial', 'local')),
            CONSTRAINT fk_user_profiles_user_id_users
                FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
        )
        """
    )
    op.execute(
        """
        CREATE TABLE conversations (
            tenant_id UUID NOT NULL,
            created_by_user_id UUID NOT NULL,
            title VARCHAR(240),
            summary TEXT,
            status VARCHAR(16) DEFAULT 'active' NOT NULL,
            id UUID NOT NULL,
            created_at TIMESTAMPTZ DEFAULT now() NOT NULL,
            updated_at TIMESTAMPTZ DEFAULT now() NOT NULL,
            CONSTRAINT pk_conversations PRIMARY KEY (id),
            CONSTRAINT uq_conversations_tenant_id_id UNIQUE (tenant_id, id),
            CONSTRAINT fk_conversations_creator_membership
                FOREIGN KEY (tenant_id, created_by_user_id)
                REFERENCES tenant_memberships (tenant_id, user_id) ON DELETE RESTRICT,
            CONSTRAINT ck_conversations_valid_status
                CHECK (status IN ('active', 'archived')),
            CONSTRAINT fk_conversations_tenant_id_tenants
                FOREIGN KEY (tenant_id) REFERENCES tenants (id) ON DELETE CASCADE
        )
        """
    )
    op.execute("CREATE INDEX ix_conversations_tenant_updated ON conversations (tenant_id, updated_at)")

    op.execute(
        """
        CREATE TABLE farms (
            tenant_id UUID NOT NULL,
            created_by_user_id UUID NOT NULL,
            name VARCHAR(160) NOT NULL,
            location_label VARCHAR(240),
            latitude NUMERIC(9, 6),
            longitude NUMERIC(9, 6),
            notes TEXT,
            id UUID NOT NULL,
            created_at TIMESTAMPTZ DEFAULT now() NOT NULL,
            updated_at TIMESTAMPTZ DEFAULT now() NOT NULL,
            CONSTRAINT pk_farms PRIMARY KEY (id),
            CONSTRAINT uq_farms_tenant_id_id UNIQUE (tenant_id, id),
            CONSTRAINT fk_farms_creator_membership
                FOREIGN KEY (tenant_id, created_by_user_id)
                REFERENCES tenant_memberships (tenant_id, user_id) ON DELETE RESTRICT,
            CONSTRAINT fk_farms_tenant_id_tenants
                FOREIGN KEY (tenant_id) REFERENCES tenants (id) ON DELETE CASCADE
        )
        """
    )
    op.execute("CREATE INDEX ix_farms_tenant_id ON farms (tenant_id)")

    op.execute(
        """
        CREATE TABLE documents (
            tenant_id UUID NOT NULL,
            uploaded_by_user_id UUID NOT NULL,
            conversation_id UUID,
            scope VARCHAR(16) NOT NULL,
            filename VARCHAR(500) NOT NULL,
            storage_key VARCHAR(1000) NOT NULL,
            content_type VARCHAR(160) NOT NULL,
            size_bytes BIGINT NOT NULL,
            sha256 VARCHAR(64),
            processing_status VARCHAR(16) DEFAULT 'uploaded' NOT NULL,
            detected_language VARCHAR(16),
            processing_error TEXT,
            id UUID NOT NULL,
            created_at TIMESTAMPTZ DEFAULT now() NOT NULL,
            updated_at TIMESTAMPTZ DEFAULT now() NOT NULL,
            CONSTRAINT pk_documents PRIMARY KEY (id),
            CONSTRAINT uq_documents_tenant_id_id UNIQUE (tenant_id, id),
            CONSTRAINT uq_documents_tenant_storage_key UNIQUE (tenant_id, storage_key),
            CONSTRAINT fk_documents_uploader_membership
                FOREIGN KEY (tenant_id, uploaded_by_user_id)
                REFERENCES tenant_memberships (tenant_id, user_id) ON DELETE RESTRICT,
            CONSTRAINT fk_documents_conversation_same_tenant
                FOREIGN KEY (tenant_id, conversation_id)
                REFERENCES conversations (tenant_id, id) ON DELETE CASCADE,
            CONSTRAINT ck_documents_valid_scope CHECK (scope IN ('conversation', 'library')),
            CONSTRAINT ck_documents_scope_conversation_consistency CHECK (
                (scope = 'conversation' AND conversation_id IS NOT NULL) OR
                (scope = 'library' AND conversation_id IS NULL)
            ),
            CONSTRAINT ck_documents_valid_processing_status
                CHECK (processing_status IN ('uploaded', 'processing', 'ready', 'failed')),
            CONSTRAINT ck_documents_positive_size CHECK (size_bytes > 0),
            CONSTRAINT fk_documents_tenant_id_tenants
                FOREIGN KEY (tenant_id) REFERENCES tenants (id) ON DELETE CASCADE
        )
        """
    )
    op.execute(
        "CREATE INDEX ix_documents_tenant_scope_status "
        "ON documents (tenant_id, scope, processing_status)"
    )

    op.execute(
        """
        CREATE TABLE fields (
            tenant_id UUID NOT NULL,
            farm_id UUID NOT NULL,
            name VARCHAR(160) NOT NULL,
            area_value NUMERIC(12, 3),
            area_unit VARCHAR(24),
            notes TEXT,
            id UUID NOT NULL,
            created_at TIMESTAMPTZ DEFAULT now() NOT NULL,
            updated_at TIMESTAMPTZ DEFAULT now() NOT NULL,
            CONSTRAINT pk_fields PRIMARY KEY (id),
            CONSTRAINT uq_fields_tenant_id_id UNIQUE (tenant_id, id),
            CONSTRAINT fk_fields_farm_same_tenant
                FOREIGN KEY (tenant_id, farm_id)
                REFERENCES farms (tenant_id, id) ON DELETE CASCADE,
            CONSTRAINT ck_fields_positive_area
                CHECK (area_value IS NULL OR area_value > 0),
            CONSTRAINT fk_fields_tenant_id_tenants
                FOREIGN KEY (tenant_id) REFERENCES tenants (id) ON DELETE CASCADE
        )
        """
    )
    op.execute("CREATE INDEX ix_fields_tenant_farm ON fields (tenant_id, farm_id)")

    op.execute(
        """
        CREATE TABLE messages (
            tenant_id UUID NOT NULL,
            conversation_id UUID NOT NULL,
            role VARCHAR(16) NOT NULL,
            content TEXT NOT NULL,
            input_type VARCHAR(16) DEFAULT 'text' NOT NULL,
            language VARCHAR(16),
            created_at TIMESTAMPTZ DEFAULT now() NOT NULL,
            id UUID NOT NULL,
            CONSTRAINT pk_messages PRIMARY KEY (id),
            CONSTRAINT uq_messages_tenant_id_id UNIQUE (tenant_id, id),
            CONSTRAINT fk_messages_conversation_same_tenant
                FOREIGN KEY (tenant_id, conversation_id)
                REFERENCES conversations (tenant_id, id) ON DELETE CASCADE,
            CONSTRAINT ck_messages_valid_role
                CHECK (role IN ('user', 'assistant', 'system', 'tool')),
            CONSTRAINT ck_messages_valid_input_type
                CHECK (input_type IN ('text', 'voice', 'system')),
            CONSTRAINT fk_messages_tenant_id_tenants
                FOREIGN KEY (tenant_id) REFERENCES tenants (id) ON DELETE CASCADE
        )
        """
    )
    op.execute(
        "CREATE INDEX ix_messages_tenant_conversation_created "
        "ON messages (tenant_id, conversation_id, created_at)"
    )

    op.execute(
        """
        CREATE TABLE background_jobs (
            tenant_id UUID NOT NULL,
            document_id UUID,
            job_type VARCHAR(48) NOT NULL,
            status VARCHAR(16) DEFAULT 'pending' NOT NULL,
            payload JSONB DEFAULT '{}' NOT NULL,
            attempt_count INTEGER DEFAULT 0 NOT NULL,
            error_message TEXT,
            available_at TIMESTAMPTZ DEFAULT now() NOT NULL,
            started_at TIMESTAMPTZ,
            finished_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ DEFAULT now() NOT NULL,
            updated_at TIMESTAMPTZ DEFAULT now() NOT NULL,
            id UUID NOT NULL,
            CONSTRAINT pk_background_jobs PRIMARY KEY (id),
            CONSTRAINT fk_background_jobs_document_same_tenant
                FOREIGN KEY (tenant_id, document_id)
                REFERENCES documents (tenant_id, id) ON DELETE CASCADE,
            CONSTRAINT ck_background_jobs_valid_status
                CHECK (status IN ('pending', 'running', 'completed', 'failed')),
            CONSTRAINT ck_background_jobs_nonnegative_attempt_count
                CHECK (attempt_count >= 0),
            CONSTRAINT fk_background_jobs_tenant_id_tenants
                FOREIGN KEY (tenant_id) REFERENCES tenants (id) ON DELETE CASCADE
        )
        """
    )
    op.execute(
        "CREATE INDEX ix_background_jobs_tenant_status_available "
        "ON background_jobs (tenant_id, status, available_at)"
    )

    op.execute(
        """
        CREATE TABLE crop_records (
            tenant_id UUID NOT NULL,
            field_id UUID NOT NULL,
            crop_name VARCHAR(120) NOT NULL,
            variety VARCHAR(120),
            planted_on DATE,
            harvested_on DATE,
            status VARCHAR(16) DEFAULT 'active' NOT NULL,
            notes TEXT,
            id UUID NOT NULL,
            created_at TIMESTAMPTZ DEFAULT now() NOT NULL,
            updated_at TIMESTAMPTZ DEFAULT now() NOT NULL,
            CONSTRAINT pk_crop_records PRIMARY KEY (id),
            CONSTRAINT uq_crop_records_tenant_id_id UNIQUE (tenant_id, id),
            CONSTRAINT fk_crop_records_field_same_tenant
                FOREIGN KEY (tenant_id, field_id)
                REFERENCES fields (tenant_id, id) ON DELETE CASCADE,
            CONSTRAINT ck_crop_records_valid_status
                CHECK (status IN ('planned', 'active', 'completed', 'cancelled')),
            CONSTRAINT ck_crop_records_harvest_after_planting
                CHECK (harvested_on IS NULL OR planted_on IS NULL OR harvested_on >= planted_on),
            CONSTRAINT fk_crop_records_tenant_id_tenants
                FOREIGN KEY (tenant_id) REFERENCES tenants (id) ON DELETE CASCADE
        )
        """
    )
    op.execute(
        "CREATE INDEX ix_crop_records_tenant_field ON crop_records (tenant_id, field_id)"
    )

    op.execute(
        """
        CREATE TABLE document_chunks (
            tenant_id UUID NOT NULL,
            document_id UUID NOT NULL,
            chunk_index INTEGER NOT NULL,
            content TEXT NOT NULL,
            page_number INTEGER,
            embedding VECTOR(1536) NOT NULL,
            created_at TIMESTAMPTZ DEFAULT now() NOT NULL,
            id UUID NOT NULL,
            CONSTRAINT pk_document_chunks PRIMARY KEY (id),
            CONSTRAINT fk_document_chunks_document_same_tenant
                FOREIGN KEY (tenant_id, document_id)
                REFERENCES documents (tenant_id, id) ON DELETE CASCADE,
            CONSTRAINT uq_document_chunks_position
                UNIQUE (tenant_id, document_id, chunk_index),
            CONSTRAINT ck_document_chunks_nonnegative_chunk_index
                CHECK (chunk_index >= 0),
            CONSTRAINT fk_document_chunks_tenant_id_tenants
                FOREIGN KEY (tenant_id) REFERENCES tenants (id) ON DELETE CASCADE
        )
        """
    )
    op.execute(
        "CREATE INDEX ix_document_chunks_embedding_hnsw "
        "ON document_chunks USING hnsw (embedding vector_cosine_ops)"
    )
    op.execute(
        "CREATE INDEX ix_document_chunks_tenant_document "
        "ON document_chunks (tenant_id, document_id)"
    )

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

    op.execute(
        """
        CREATE TABLE message_sources (
            tenant_id UUID NOT NULL,
            message_id UUID NOT NULL,
            document_id UUID,
            source_type VARCHAR(24) NOT NULL,
            title VARCHAR(500) NOT NULL,
            url TEXT,
            page_number INTEGER,
            retrieved_at TIMESTAMPTZ,
            metadata JSONB DEFAULT '{}' NOT NULL,
            created_at TIMESTAMPTZ DEFAULT now() NOT NULL,
            id UUID NOT NULL,
            CONSTRAINT pk_message_sources PRIMARY KEY (id),
            CONSTRAINT fk_message_sources_message_same_tenant
                FOREIGN KEY (tenant_id, message_id)
                REFERENCES messages (tenant_id, id) ON DELETE CASCADE,
            CONSTRAINT fk_message_sources_document_same_tenant
                FOREIGN KEY (tenant_id, document_id)
                REFERENCES documents (tenant_id, id) ON DELETE RESTRICT,
            CONSTRAINT ck_message_sources_valid_source_type
                CHECK (source_type IN ('web', 'document', 'weather', 'farm_record')),
            CONSTRAINT fk_message_sources_tenant_id_tenants
                FOREIGN KEY (tenant_id) REFERENCES tenants (id) ON DELETE CASCADE
        )
        """
    )
    op.execute(
        "CREATE INDEX ix_message_sources_tenant_message "
        "ON message_sources (tenant_id, message_id)"
    )

    op.execute(
        """
        CREATE TABLE farm_events (
            tenant_id UUID NOT NULL,
            field_id UUID NOT NULL,
            crop_record_id UUID,
            source_message_id UUID,
            source_document_id UUID,
            event_type VARCHAR(32) NOT NULL,
            occurred_on DATE,
            verification_status VARCHAR(16) DEFAULT 'unverified' NOT NULL,
            details JSONB DEFAULT '{}' NOT NULL,
            notes TEXT,
            created_at TIMESTAMPTZ DEFAULT now() NOT NULL,
            updated_at TIMESTAMPTZ DEFAULT now() NOT NULL,
            id UUID NOT NULL,
            CONSTRAINT pk_farm_events PRIMARY KEY (id),
            CONSTRAINT uq_farm_events_tenant_id_id UNIQUE (tenant_id, id),
            CONSTRAINT fk_farm_events_field_same_tenant
                FOREIGN KEY (tenant_id, field_id)
                REFERENCES fields (tenant_id, id) ON DELETE CASCADE,
            CONSTRAINT fk_farm_events_crop_same_tenant
                FOREIGN KEY (tenant_id, crop_record_id)
                REFERENCES crop_records (tenant_id, id) ON DELETE RESTRICT,
            CONSTRAINT fk_farm_events_message_same_tenant
                FOREIGN KEY (tenant_id, source_message_id)
                REFERENCES messages (tenant_id, id) ON DELETE RESTRICT,
            CONSTRAINT fk_farm_events_document_same_tenant
                FOREIGN KEY (tenant_id, source_document_id)
                REFERENCES documents (tenant_id, id) ON DELETE RESTRICT,
            CONSTRAINT ck_farm_events_valid_event_type CHECK (
                event_type IN (
                    'fertilizer_application', 'irrigation', 'pest_observation',
                    'planting', 'harvest', 'soil_test', 'other'
                )
            ),
            CONSTRAINT ck_farm_events_valid_verification_status
                CHECK (verification_status IN ('unverified', 'confirmed', 'rejected')),
            CONSTRAINT fk_farm_events_tenant_id_tenants
                FOREIGN KEY (tenant_id) REFERENCES tenants (id) ON DELETE CASCADE
        )
        """
    )
    op.execute(
        "CREATE INDEX ix_farm_events_tenant_field_occurred "
        "ON farm_events (tenant_id, field_id, occurred_on)"
    )


def downgrade() -> None:
    op.drop_table("farm_events")
    op.drop_table("message_sources")
    op.drop_table("memories")
    op.drop_table("document_chunks")
    op.drop_table("crop_records")
    op.drop_table("background_jobs")
    op.drop_table("messages")
    op.drop_table("fields")
    op.drop_table("documents")
    op.drop_table("farms")
    op.drop_table("conversations")
    op.drop_table("user_profiles")
    op.drop_table("tenant_memberships")
    op.drop_table("users")
    op.drop_table("tenants")
