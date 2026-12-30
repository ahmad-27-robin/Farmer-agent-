"""SQLAlchemy models. Import all models here for Alembic metadata discovery."""

from app.models.auth import Tenant, TenantMembership, User, UserProfile, UserSession
from app.models.documents import Document, DocumentChunk
from app.models.farm import CropRecord, Farm, FarmEvent, Field
from app.models.jobs import BackgroundJob
from app.models.messaging import Conversation, Message, MessageSource
from app.models.vision import ImageDiagnosis, MessageAttachment

__all__ = [
    "BackgroundJob",
    "Conversation",
    "CropRecord",
    "Document",
    "DocumentChunk",
    "Farm",
    "FarmEvent",
    "Field",
    "Message",
    "MessageSource",
    "MessageAttachment",
    "ImageDiagnosis",
    "Tenant",
    "TenantMembership",
    "User",
    "UserProfile",
    "UserSession",
]
