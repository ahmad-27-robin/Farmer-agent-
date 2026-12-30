import uuid

from pydantic import BaseModel, ConfigDict, Field


class VoiceSessionRequest(BaseModel):
    sdp: str = Field(min_length=1, max_length=100_000)


class VoiceSessionResponse(BaseModel):
    session_id: str
    sdp: str


class VoiceSessionEndResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: str


class VoiceImageAttachmentResponse(BaseModel):
    id: uuid.UUID
    filename: str
    content_type: str
    attachment_number: int
