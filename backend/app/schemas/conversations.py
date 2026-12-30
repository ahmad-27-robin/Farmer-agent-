import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.vision import VisionCandidate


class ConversationCreate(BaseModel):
    title: str | None = Field(default=None, max_length=240)


class ConversationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str | None
    summary: str | None
    status: str
    created_at: datetime
    updated_at: datetime


class SourceResponse(BaseModel):
    citation_id: str
    title: str
    url: str | None
    excerpt: str = ""
    retrieved_at: datetime | None = None
    published_date: str | None = None
    provider: str | None = None
    source_type: Literal["web", "document", "weather", "farm_record"] = "web"
    document_id: uuid.UUID | None = None
    page_number: int | None = None


class ImageAttachmentResponse(BaseModel):
    id: uuid.UUID
    filename: str
    content_type: str


class ImageDiagnosisResponse(BaseModel):
    id: uuid.UUID
    document_id: uuid.UUID
    status: str
    crop_label: str | None
    crop_confidence: float | None
    crop_candidates: list[VisionCandidate]
    condition_candidates: list[VisionCandidate]
    message: str | None
    model_repository: str
    model_revision: str
    crop_model_used: str | None
    crop_detector: str | None
    inference_ms: int | None


class MessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    conversation_id: uuid.UUID
    role: str
    content: str
    input_type: str
    language: str | None
    created_at: datetime
    sources: list[SourceResponse] = Field(default_factory=list)
    attachments: list[ImageAttachmentResponse] = Field(default_factory=list)
    image_diagnoses: list[ImageDiagnosisResponse] = Field(default_factory=list)


class ChatMessageRequest(BaseModel):
    content: str = Field(default="", max_length=12_000)
    language: Literal["en", "ur"] | None = None
    attachment_ids: list[uuid.UUID] = Field(default_factory=list, max_length=3)

    @model_validator(mode="after")
    def require_text_or_photo(self) -> "ChatMessageRequest":
        if not self.content.strip() and not self.attachment_ids:
            raise ValueError("Write a message or attach a leaf photo")
        if len(set(self.attachment_ids)) != len(self.attachment_ids):
            raise ValueError("The same photo cannot be attached twice")
        return self


class ChatTurnResponse(BaseModel):
    conversation: ConversationResponse
    user_message: MessageResponse
    assistant_message: MessageResponse
    memory_review_scheduled: bool
