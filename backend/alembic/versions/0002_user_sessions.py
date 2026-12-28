"""Add revocable, rotating refresh-token sessions.

Revision ID: 0002_user_sessions
Revises: 0001_initial_schema
Create Date: 2026-12-27
"""

from typing import Sequence, Union

from alembic import op

revision: str = "0002_user_sessions"
down_revision: Union[str, None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE user_sessions (
            tenant_id UUID NOT NULL,
            user_id UUID NOT NULL,
            token_hash VARCHAR(64) NOT NULL,
            family_id UUID NOT NULL,
            expires_at TIMESTAMPTZ NOT NULL,
            revoked_at TIMESTAMPTZ,
            last_used_at TIMESTAMPTZ,
            user_agent VARCHAR(500),
            id UUID NOT NULL,
            created_at TIMESTAMPTZ DEFAULT now() NOT NULL,
            CONSTRAINT pk_user_sessions PRIMARY KEY (id),
            CONSTRAINT uq_user_sessions_token_hash UNIQUE (token_hash),
            CONSTRAINT fk_user_sessions_membership
                FOREIGN KEY (tenant_id, user_id)
                REFERENCES tenant_memberships (tenant_id, user_id) ON DELETE CASCADE,
            CONSTRAINT fk_user_sessions_tenant_id_tenants
                FOREIGN KEY (tenant_id) REFERENCES tenants (id) ON DELETE CASCADE,
            CONSTRAINT fk_user_sessions_user_id_users
                FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
        )
        """
    )
    op.execute("CREATE INDEX ix_user_sessions_user_id ON user_sessions (user_id)")
    op.execute("CREATE INDEX ix_user_sessions_expires_at ON user_sessions (expires_at)")


def downgrade() -> None:
    op.drop_table("user_sessions")
