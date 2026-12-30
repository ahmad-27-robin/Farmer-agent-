import uuid
from datetime import datetime
from typing import Literal

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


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


class ChatMessageRequest(BaseModel):
    content: str = Field(min_length=1, max_length=12_000)
    language: Literal["en", "ur"] | None = None


class ChatTurnResponse(BaseModel):
    conversation: ConversationResponse
    user_message: MessageResponse
    assistant_message: MessageResponse
    memory_review_scheduled: bool
