import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.documents import Document


class DocumentRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list_library(self, tenant_id: uuid.UUID) -> list[Document]:
        result = await self.session.scalars(
            select(Document)
            .where(
                Document.tenant_id == tenant_id,
                Document.scope == "library",
                Document.asset_type == "document",
            )
            .order_by(Document.created_at.desc())
            .limit(200)
        )
        return list(result.all())

    async def get_for_tenant(self, tenant_id: uuid.UUID, document_id: uuid.UUID) -> Document | None:
        result = await self.session.execute(
            select(Document).where(Document.tenant_id == tenant_id, Document.id == document_id)
        )
        return result.scalar_one_or_none()

    async def get_duplicate(
        self, *, tenant_id: uuid.UUID, sha256: str, scope: str
    ) -> Document | None:
        result = await self.session.execute(
            select(Document)
            .where(
                Document.tenant_id == tenant_id,
                Document.scope == scope,
                Document.sha256 == sha256,
            )
            .order_by(Document.created_at.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()
