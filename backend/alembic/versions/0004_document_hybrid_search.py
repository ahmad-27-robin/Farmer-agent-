"""Index extracted document text for hybrid RAG search.

Revision ID: 0004_document_hybrid_search
Revises: 0003_file_based_memory
Create Date: 2026-12-28
"""

from typing import Sequence, Union

from alembic import op

revision: str = "0004_document_hybrid_search"
down_revision: Union[str, None] = "0003_file_based_memory"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        "CREATE INDEX ix_document_chunks_content_fts ON document_chunks "
        "USING gin (to_tsvector('simple', content))"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_document_chunks_content_fts")
